"""La configuración de operación, desde la ruta hasta la base de datos."""

from collections.abc import Iterator
from datetime import UTC
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from atalayacoin.infrastructure.config import load_settings
from atalayacoin.infrastructure.persistence.database import build_engine
from atalayacoin.infrastructure.persistence.models import AuditLog
from atalayacoin.main import build_app, load_operating_settings
from tests.conftest import API_TOKEN

ALEMBIC_INI = Path(__file__).parents[2] / "alembic.ini"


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
    app = build_app(load_settings(), engine)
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


def test_there_is_only_one_row(client: TestClient, engine: Engine) -> None:
    client.patch("/settings", json={"max_order_usdt": "5"})

    with engine.connect() as connection, pytest.raises(IntegrityError):
        connection.execute(
            text(
                "INSERT INTO operating_settings (id, autonomy, shadow_enabled, risk_per_trade)"
                " VALUES (2, 'auto', 1, '0.02')"
            )
        )


@pytest.mark.parametrize("change", ["risk_per_trade = '0.5'", "autonomy = 'total'"])
def test_values_edited_by_hand_are_also_checked(
    client: TestClient, engine: Engine, change: str
) -> None:
    client.patch("/settings", json={"max_order_usdt": "5"})
    with engine.begin() as connection:
        connection.execute(text(f"UPDATE operating_settings SET {change}"))  # noqa: S608

    with pytest.raises(SystemExit, match="base de datos"):
        load_operating_settings(engine)
    assert client.get("/settings").status_code == 422
