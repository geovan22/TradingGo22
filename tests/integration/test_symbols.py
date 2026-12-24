"""Las criptos disponibles, desde la ruta hasta la base de datos y Binance."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from atalayacoin import main
from atalayacoin.application.symbols import OPERATING_SYMBOLS, SymbolCatalog
from atalayacoin.domain.market.symbol import Symbol
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData
from atalayacoin.infrastructure.config import load_settings
from atalayacoin.infrastructure.persistence.database import build_engine
from atalayacoin.infrastructure.persistence.settings_repository import SqlSettingsRepository
from atalayacoin.infrastructure.persistence.symbol_repository import SqlSymbolRepository
from tests.conftest import API_TOKEN
from tests.fakes import FIXTURES, RECORDED_AT, FakeBinance, MovableClock

ALEMBIC_INI = Path(__file__).parents[2] / "alembic.ini"
BITCOIN, DOGE = json.loads((FIXTURES / "exchange_info.json").read_text())["symbols"]
TICKERS = json.loads((FIXTURES / "ticker_24hr_mini.json").read_text())


class FakeMarket(FakeBinance):
    """Los seis pares, con los filtros grabados de BTC, salvo DOGE, que tiene los suyos."""

    def __init__(self) -> None:
        super().__init__()
        self.pairs = {name: BITCOIN | {"symbol": name} for name in OPERATING_SYMBOLS}
        self.pairs["DOGEUSDT"] = DOGE
        self.tickers = {raw["symbol"]: raw for raw in TICKERS}
        self.answer = self.respond

    def respond(self, request: httpx2.Request) -> httpx2.Response:
        names = json.loads(request.url.params["symbols"])
        if request.url.path.endswith("exchangeInfo"):
            return self.reply({"symbols": [self.pairs[name] for name in names]})
        return self.reply([self.tickers[name] for name in names])

    def times_asked(self, path: str) -> int:
        return sum(request.url.path.endswith(path) for request in self.requests)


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
def catalog(engine: Engine, market: BinanceMarketData, clock: MovableClock) -> SymbolCatalog:
    return SymbolCatalog(market, SqlSymbolRepository(engine), SqlSettingsRepository(engine), clock)


@pytest.fixture
def client(engine: Engine, market: BinanceMarketData) -> Iterator[TestClient]:
    app = main.build_app(load_settings(), engine, market)
    with TestClient(app, headers={"Authorization": f"Bearer {API_TOKEN}"}) as client:
        yield client


def available(client: TestClient) -> dict[str, Any]:
    return {item["name"]: item for item in client.get("/symbols").json()}


def test_what_each_pair_needs(client: TestClient) -> None:
    client.patch("/settings", json={"capital_limit_usdt": "20", "max_order_usdt": "6"})

    answer = client.get("/symbols").json()

    assert [item["name"] for item in answer] == list(OPERATING_SYMBOLS)
    volume = next(raw["quoteVolume"] for raw in TICKERS if raw["symbol"] == "BTCUSDT")
    assert answer[0] == {
        "name": "BTCUSDT",
        "trading": True,
        "daily_volume_usdt": volume,
        "min_order_usdt": "6.00",
        "capital_needed_usdt": "24.00",
        "problems": ["necesita un capital de 24.00 USDT"],
    }
    doge = answer[-1]
    assert (doge["min_order_usdt"], doge["capital_needed_usdt"]) == ("1.20", "4.80")
    assert doge["problems"] == []


def test_a_lower_risk_needs_more_capital(client: TestClient) -> None:
    client.patch("/settings", json={"risk_per_trade": "0.005"})

    assert available(client)["DOGEUSDT"]["capital_needed_usdt"] == "9.60"


def test_without_amounts_nothing_can_be_traded(client: TestClient) -> None:
    assert available(client)["DOGEUSDT"]["problems"] == [
        "falta configurar el capital",
        "falta configurar el valor máximo por orden",
    ]


def test_every_problem_is_explained(client: TestClient, binance: FakeMarket) -> None:
    client.patch("/settings", json={"capital_limit_usdt": "100", "max_order_usdt": "5.99"})
    binance.pairs["BTCUSDT"] = BITCOIN | {"status": "BREAK"}
    binance.tickers["BTCUSDT"] = binance.tickers["BTCUSDT"] | {"quoteVolume": "9999999.99"}

    bitcoin = available(client)["BTCUSDT"]

    assert not bitcoin["trading"]
    assert bitcoin["problems"] == [
        "Binance no permite operarlo en este momento",
        "en 24 horas movió menos de 10000000 USDT",
        "necesita un valor máximo por orden de 6.00 USDT",
    ]


def test_filters_are_asked_once_a_day(
    catalog: SymbolCatalog, binance: FakeMarket, clock: MovableClock
) -> None:
    first = catalog.symbols()
    clock.time += timedelta(days=1)
    assert {s.name: s for s in catalog.symbols()} == {s.name: s for s in first}
    assert binance.times_asked("exchangeInfo") == 1

    binance.pairs["DOGEUSDT"] = BITCOIN | {"symbol": "DOGEUSDT"}
    clock.time += timedelta(seconds=1)
    updated = {symbol.name: symbol for symbol in catalog.symbols()}

    assert binance.times_asked("exchangeInfo") == 2
    assert updated["DOGEUSDT"].filters.min_notional == Decimal(5)
    assert {s.name: s for s in catalog.symbols()} == updated
    assert binance.times_asked("exchangeInfo") == 2


def test_volumes_are_always_current(client: TestClient, binance: FakeMarket) -> None:
    available(client)
    available(client)

    assert binance.times_asked("ticker/24hr") == 2


def test_without_binance_it_says_so(client: TestClient, binance: FakeMarket) -> None:
    binance.answer = lambda _: binance.reply({}, 429, **{"Retry-After": "60"})

    response = client.get("/symbols")

    assert response.status_code == 503
    assert "pidió esperar" in response.json()["detail"]


def test_simultaneous_changes_wait_their_turn(engine: Engine, catalog: SymbolCatalog) -> None:
    symbols = catalog.symbols()
    settings = SqlSettingsRepository(engine)
    repository = SqlSymbolRepository(engine)
    paused = [replace(symbol, trading=False) for symbol in symbols]

    with ThreadPoolExecutor() as pool:

        def change(current: Any) -> Any:
            waiting.append(pool.submit(repository.save, paused, RECORDED_AT))
            with pytest.raises(TimeoutError):
                waiting[0].result(timeout=0.3)
            return replace(current, max_order_usdt=Decimal(5))

        waiting: list[Any] = []
        settings.update(change, RECORDED_AT)
        waiting[0].result(timeout=10)

    assert settings.load().max_order_usdt == Decimal(5)
    assert not any(symbol.trading for symbol in catalog.symbols())


def test_only_what_was_asked_is_loaded(engine: Engine, catalog: SymbolCatalog) -> None:
    catalog.refresh()

    found: list[Symbol] = SqlSymbolRepository(engine).load(["DOGEUSDT"], RECORDED_AT)

    assert [symbol.name for symbol in found] == ["DOGEUSDT"]


def test_at_startup_they_are_always_refreshed(
    catalog: SymbolCatalog, binance: FakeMarket, engine: Engine
) -> None:
    catalog.symbols()
    with engine.begin() as connection:
        connection.execute(text("UPDATE symbols SET min_notional = '0'"))

    main.refresh_filters(catalog)

    assert binance.times_asked("exchangeInfo") == 2
    assert {symbol.filters.min_notional for symbol in catalog.symbols()} == {1, 5}


def test_the_app_starts_without_binance(
    catalog: SymbolCatalog, binance: FakeMarket, caplog: pytest.LogCaptureFixture
) -> None:
    binance.answer = lambda _: binance.reply({}, 503)

    main.refresh_filters(catalog)

    assert caplog.records[-1].message == "No se pudieron actualizar los filtros"
