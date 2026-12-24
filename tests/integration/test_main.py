import json
import logging
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from atalayacoin import main
from atalayacoin.application.candle_updates import CandleUpdates
from atalayacoin.domain.trading.settings import OperatingSettings
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData
from atalayacoin.infrastructure.clock import SystemClock
from atalayacoin.infrastructure.config import load_settings
from atalayacoin.infrastructure.persistence.database import build_engine
from atalayacoin.infrastructure.structured_logging import configure_logging
from tests.conftest import API_TOKEN

ALEMBIC_INI = Path(__file__).parents[2] / "alembic.ini"


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Reemplaza el servidor: prueba la app una vez y termina."""
    calls: list[dict[str, Any]] = []

    def run(app: FastAPI, **options: Any) -> None:
        with TestClient(app) as client:
            calls.append({**options, "health": client.get("/health").json()})
        logging.getLogger("uvicorn.error").info("clave %s", API_TOKEN)

    monkeypatch.setattr("uvicorn.run", run)
    monkeypatch.setattr(
        httpx2.HTTPTransport, "handle_request", lambda _self, _request: httpx2.Response(200)
    )
    return calls


def test_main_listens_only_here_and_filters_the_log(
    served: list[dict[str, Any]], capsys: pytest.CaptureFixture[str]
) -> None:
    command.upgrade(Config(ALEMBIC_INI), "head")

    main.main()

    output = capsys.readouterr().out
    assert served[0]["health"] == {
        "status": "ok",
        "components": {"database": "ok", "binance": "ok"},
    }
    assert served[0]["host"] == "127.0.0.1"
    assert served[0]["access_log"] is False
    assert served[0]["log_config"] is None
    assert "AtalayaCoin arranca" in output
    assert "clave ***" in output
    assert API_TOKEN not in output
    assert "data-api.binance.vision" not in output


def test_main_stops_if_migrations_are_missing(served: list[dict[str, Any]]) -> None:
    with pytest.raises(SystemExit, match="alembic upgrade head"):
        main.main()

    assert served == []


def test_main_explains_that_the_database_is_newer_than_the_code(
    served: list[dict[str, Any]],
) -> None:
    command.upgrade(Config(ALEMBIC_INI), "head")
    engine = build_engine(load_settings().database_url.get_secret_value())
    with engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = 'ffffffffffff'"))
    engine.dispose()

    with pytest.raises(SystemExit, match="git pull"):
        main.main()

    assert served == []


def test_health_fails_if_nothing_responds(tmp_path: Path, updates: CandleUpdates) -> None:
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}")  # una carpeta, no un archivo
    market_data = BinanceMarketData(SystemClock())  # sin red en las pruebas

    with TestClient(main.build_app(load_settings(), engine, market_data, updates)) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["components"] == {"database": "error", "binance": "error"}


def test_startup_log_warns_and_hides_secrets(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TRADING_MODE", "live")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:clave-db@host/db")
    settings = load_settings()

    configure_logging(settings.secret_values())
    main.log_startup(settings, OperatingSettings(max_order_usdt=Decimal(5)))

    output = capsys.readouterr().out
    mode, missing, info = (json.loads(line) for line in output.splitlines())
    assert mode["level"] == "WARNING"
    assert "demo" in mode["message"]
    assert missing["level"] == "WARNING"
    assert missing["missing"] == ["capital_limit_usdt"]
    assert info["mode"] == "demo"
    assert info["max_order_usdt"] == "5"
    assert API_TOKEN not in output
    assert "clave-db" not in output


def test_invalid_configuration_stops_with_a_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_TOKEN", "clave-corta")

    with pytest.raises(SystemExit) as error:
        main.main()

    assert "API_TOKEN" in str(error.value)
    assert "clave-corta" not in str(error.value)
