"""La configuración de operación, desde la ruta hasta la base de datos."""

from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from atalayacoin.domain.trading.mode import Autonomy
from atalayacoin.domain.trading.settings import OperatingSettings
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData
from atalayacoin.infrastructure.clock import SystemClock
from atalayacoin.infrastructure.config import load_settings
from atalayacoin.infrastructure.persistence.database import build_engine
from atalayacoin.infrastructure.persistence.models import AuditLog
from atalayacoin.infrastructure.persistence.settings_repository import SqlSettingsRepository
from atalayacoin.main import build_app, load_operating_settings
from tests.conftest import API_TOKEN

ALEMBIC_INI = Path(__file__).parents[2] / "alembic.ini"
NOW = datetime(2026, 12, 24, 6, 0, tzinfo=UTC)


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Engine]:
    url = f"sqlite:///{(tmp_path / 'app.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config(ALEMBIC_INI), "head")
    engine = build_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine: Engine) -> Iterator[TestClient]:
    app = build_app(load_settings(), engine, BinanceMarketData(SystemClock()))
    headers = {"Authorization": f"Bearer {API_TOKEN}"}
    with TestClient(app, headers=headers, raise_server_exceptions=False) as client:
        yield client


def audit(engine: Engine) -> list[AuditLog]:
    with Session(engine) as session:
        return list(session.scalars(select(AuditLog).order_by(AuditLog.id)))


def test_initial_values(client: TestClient) -> None:
    assert client.get("/settings").json() == {
        "autonomy": "manual",
        "shadow_enabled": True,
        "capital_limit_usdt": None,
        "max_order_usdt": None,
        "risk_per_trade": "0.01",
        "telegram_chat_id": None,
        "missing_to_trade": ["capital_limit_usdt", "max_order_usdt"],
    }


def test_changes_are_kept_and_audited(client: TestClient, engine: Engine) -> None:
    first = client.patch("/settings", json={"capital_limit_usdt": "20", "max_order_usdt": 5})
    second = client.patch("/settings", json={"capital_limit_usdt": "30.50"})

    assert (first.status_code, second.status_code) == (200, 200)
    saved = client.get("/settings").json()
    assert saved["capital_limit_usdt"] == "30.5"
    assert saved["max_order_usdt"] == "5"
    assert saved["missing_to_trade"] == []

    rows = audit(engine)
    assert [row.action for row in rows] == ["settings_changed"] * 2
    assert rows[1].details == {"capital_limit_usdt": {"previous": "20", "new": "30.50"}}
    assert rows[1].at.tzinfo is UTC


def test_every_setting_is_read_back(client: TestClient) -> None:
    values = {
        "autonomy": "semi",
        "shadow_enabled": False,
        "capital_limit_usdt": "20",
        "max_order_usdt": "5",
        "risk_per_trade": "0.005",
        "telegram_chat_id": 123456789,
    }

    client.patch("/settings", json=values)

    assert client.get("/settings").json() == {**values, "missing_to_trade": []}


def test_only_real_changes_are_audited(client: TestClient, engine: Engine) -> None:
    client.patch("/settings", json={})
    client.patch("/settings", json={"autonomy": "manual"})
    assert audit(engine) == []

    client.patch("/settings", json={"max_order_usdt": "5", "risk_per_trade": "0.010"})
    assert [row.details for row in audit(engine)] == [
        {"max_order_usdt": {"previous": None, "new": "5"}}
    ]


@pytest.mark.parametrize("already_saved", [False, True])
def test_simultaneous_changes_wait_their_turn(engine: Engine, already_saved: bool) -> None:
    repository = SqlSettingsRepository(engine)
    if already_saved:
        repository.update(lambda s: replace(s, max_order_usdt=Decimal(5)), NOW)
    second: list[Future[OperatingSettings]] = []

    def first_change(current: OperatingSettings) -> OperatingSettings:
        second.append(
            pool.submit(repository.update, lambda s: replace(s, autonomy=Autonomy.MANUAL), NOW)
        )
        with pytest.raises(TimeoutError):  # espera a que termine este cambio
            second[0].result(timeout=0.3)
        return replace(current, autonomy=Autonomy.AUTO)

    with ThreadPoolExecutor() as pool:
        repository.update(first_change, NOW)
        answer = second[0].result(timeout=10)

    assert answer == repository.load()
    assert answer.autonomy is Autonomy.MANUAL
    assert audit(engine)[-1].at == NOW
    assert [row.details for row in audit(engine)][-2:] == [
        {"autonomy": {"previous": "manual", "new": "auto"}},
        {"autonomy": {"previous": "auto", "new": "manual"}},
    ]


def test_an_amount_can_be_removed_to_stop_trading(client: TestClient) -> None:
    client.patch("/settings", json={"capital_limit_usdt": "20", "max_order_usdt": "5"})

    response = client.patch("/settings", json={"capital_limit_usdt": None})

    assert response.json()["missing_to_trade"] == ["capital_limit_usdt"]


@pytest.mark.parametrize(
    "body",
    [
        {"risk_per_trade": "0.05"},
        {"risk_per_trade": None},
        {"risk_per_trade": 0.01},
        {"autonomy": "total"},
        {"autonomy": None},
        {"shadow_enabled": None},
        {"capital_limit_usdt": "NaN"},
        {"capital_limit_usdt": "1E+30"},
        {"telegram_chat_id": -5},
        {"telegram_chat_id": 2**80},
        {"telegram_chat_id": True},
        {"telegram_chat_id": 123.0},
        {"max_order": "5"},
        {"trading_mode": "live"},
        {"max_order_usdt": "5", "risk_per_trade": "0.05"},
    ],
)
def test_invalid_changes_are_rejected_completely(
    client: TestClient, engine: Engine, body: dict[str, Any]
) -> None:
    before = client.get("/settings").json()

    response = client.patch("/settings", json=body)

    assert response.status_code == 422
    assert client.get("/settings").json() == before
    assert audit(engine) == []


@pytest.mark.parametrize(
    "body",
    [
        '{"capital_limit_usdt": NaN}',
        '{"capital_limit_usdt": 1e999}',
        '{"autonomy": "\\ud800"}',
        '{"\\ud800": 1}',
    ],
)
def test_values_that_json_cannot_repeat_are_rejected(client: TestClient, body: str) -> None:
    response = client.patch("/settings", content=body, headers={"Content-Type": "application/json"})

    assert response.status_code == 422
    assert "input" not in response.json()["detail"][0]


def test_there_is_only_one_row(client: TestClient, engine: Engine) -> None:
    client.patch("/settings", json={"max_order_usdt": "5"})

    with engine.connect() as connection, pytest.raises(IntegrityError):
        connection.execute(
            text(
                "INSERT INTO operating_settings (id, autonomy, shadow_enabled, risk_per_trade)"
                " VALUES (2, 'auto', 1, '0.02')"
            )
        )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("risk_per_trade = '0.5'", "risk_per_trade"),
        ("risk_per_trade = '1%'", "'1%'"),
        ("capital_limit_usdt = '50,5'", "'50,5'"),
        ("capital_limit_usdt = ''", "''"),
        ("autonomy = 'total'", "'total'"),
        ("shadow_enabled = 'false'", "'false'"),
        ("telegram_chat_id = 'abc'", "telegram_chat_id"),
        ("telegram_chat_id = 1.5", "telegram_chat_id"),
    ],
)
def test_values_edited_by_hand_are_also_checked(
    client: TestClient, engine: Engine, change: str, message: str
) -> None:
    client.patch("/settings", json={"max_order_usdt": "5"})
    with engine.begin() as connection:
        connection.execute(text(f"UPDATE operating_settings SET {change}"))  # noqa: S608

    with pytest.raises(SystemExit, match=f"base de datos.*{message}"):
        load_operating_settings(engine)
    assert client.get("/settings").status_code == 422
