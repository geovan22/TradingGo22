"""La app completa, con base de datos real y un Binance simulado."""

from collections.abc import Iterator
from pathlib import Path

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from atalayacoin import main
from atalayacoin.application.candle_updates import CandleUpdates
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData
from atalayacoin.infrastructure.config import load_settings
from atalayacoin.infrastructure.persistence.database import build_engine
from tests.conftest import API_TOKEN
from tests.fakes import FakeMarket, FakeSync, MovableClock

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
def binance() -> FakeMarket:
    return FakeMarket()


@pytest.fixture
def clock() -> MovableClock:
    return MovableClock()


@pytest.fixture
def market(binance: FakeMarket, clock: MovableClock) -> Iterator[BinanceMarketData]:
    market = BinanceMarketData(clock, httpx2.MockTransport(binance.handle))
    yield market
    market.close()


@pytest.fixture
def sync() -> FakeSync:
    return FakeSync()


@pytest.fixture
def updates(sync: FakeSync) -> Iterator[CandleUpdates]:
    updates = CandleUpdates(sync)
    yield updates
    sync.release.set()
    updates.close()


@pytest.fixture
def client(
    engine: Engine, market: BinanceMarketData, updates: CandleUpdates
) -> Iterator[TestClient]:
    app = main.build_app(load_settings(), engine, market, updates)
    headers = {"Authorization": f"Bearer {API_TOKEN}"}
    with TestClient(app, headers=headers, raise_server_exceptions=False) as client:
        yield client
