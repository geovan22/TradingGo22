"""Lectura de datos públicos, con respuestas grabadas de Binance el 2026-12-24."""

import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from email.utils import format_datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest

from atalayacoin.domain.market.timeframe import EPOCH, Timeframe
from atalayacoin.domain.ports.market_data import MarketDataError, RateLimitedError
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData

FIXTURES = Path(__file__).parents[1] / "fixtures" / "binance"
KLINES = json.loads((FIXTURES / "klines_btcusdt_4h.json").read_text())
EXCHANGE_INFO = json.loads((FIXTURES / "exchange_info.json").read_text())

RECORDED_AT = datetime(2026, 12, 24, 6, 11, 25, tzinfo=UTC)
START = datetime(2026, 12, 23, 20, tzinfo=UTC)
END = datetime(2026, 12, 24, 12, tzinfo=UTC)


class MovableClock:
    def __init__(self) -> None:
        self.time = RECORDED_AT

    def now(self) -> datetime:
        return self.time


class FakeBinance:
    """Responde lo que se le indique y recuerda lo que le pidieron."""

    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.time = RECORDED_AT
        self.answer: Callable[[httpx2.Request], httpx2.Response] = lambda _: self.reply({})

    def reply(self, body: Any, status: int = 200, **headers: str) -> httpx2.Response:
        date = format_datetime(self.time, usegmt=True)
        return httpx2.Response(status, json=body, headers={"Date": date, **headers})

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.answer(request)


@pytest.fixture
def clock() -> MovableClock:
    return MovableClock()


@pytest.fixture
def binance() -> FakeBinance:
    return FakeBinance()


@pytest.fixture
def market(clock: MovableClock, binance: FakeBinance) -> Iterator[BinanceMarketData]:
    market = BinanceMarketData(clock, httpx2.MockTransport(binance.handle))
    yield market
    market.close()


def test_the_open_candle_is_left_out(market: BinanceMarketData, binance: FakeBinance) -> None:
    binance.answer = lambda _: binance.reply(KLINES)

    candles = market.candles("BTCUSDT", Timeframe.H4, START, END)

    assert [candle.open_time for candle in candles] == [START, START + timedelta(hours=4)]
    first = candles[0]
    assert (first.open, first.high) == (Decimal("47087.08"), Decimal("47368"))
    assert (first.low, first.close) == (Decimal("46833.9"), Decimal("47067.71"))
    assert first.volume == Decimal("2840.23355")
    assert first.quote_volume == Decimal("133721089.5995274")
    assert first.taker_buy_volume == Decimal("1615.5982")
    assert first.trades == 527768


def test_what_is_asked_to_binance(market: BinanceMarketData, binance: FakeBinance) -> None:
    binance.answer = lambda _: binance.reply([])

    assert market.candles("BTCUSDT", Timeframe.H4, START, END) == []

    url = binance.requests[0].url
    assert (url.host, url.path) == ("data-api.binance.vision", "/api/v3/klines")
    assert dict(url.params) == {
        "symbol": "BTCUSDT",
        "interval": "4h",
        "startTime": "1798056000000",
        "endTime": "1798113599999",
        "limit": "1000",
    }


@pytest.mark.parametrize(
    ("computer", "exchange", "closed"),
    [
        (timedelta(seconds=1), timedelta(seconds=1), 2),  # recién cerrada: puede cambiar
        (timedelta(seconds=2), timedelta(seconds=2), 3),
        (timedelta(hours=1), timedelta(seconds=-5), 2),  # reloj del equipo adelantado
        (timedelta(seconds=-5), timedelta(seconds=5), 2),  # se pidió antes del cierre
    ],
)
def test_a_candle_counts_only_after_it_closes(
    market: BinanceMarketData,
    binance: FakeBinance,
    clock: MovableClock,
    computer: timedelta,
    exchange: timedelta,
    closed: int,
) -> None:
    closes = datetime(2026, 12, 24, 8, tzinfo=UTC)
    clock.time, binance.time = closes + computer, closes + exchange
    binance.answer = lambda _: binance.reply(KLINES)

    assert len(market.candles("BTCUSDT", Timeframe.H4, START, END)) == closed


def test_long_periods_are_asked_in_pages(market: BinanceMarketData, binance: FakeBinance) -> None:
    quarter = timedelta(minutes=15)
    start = datetime(2026, 11, 1, tzinfo=UTC)

    def answer(request: httpx2.Request) -> httpx2.Response:
        first = int(request.url.params["startTime"])
        last = int(request.url.params["endTime"])
        opens = range(first, last + 1, 900_000)[:1000]
        return binance.reply([[time, *KLINES[0][1:]] for time in opens])

    binance.answer = answer

    candles = market.candles("BTCUSDT", Timeframe.M15, start, start + 2500 * quarter)

    assert [c.open_time for c in candles] == [start + i * quarter for i in range(2500)]
    assert len(binance.requests) == 3


def test_symbols_and_their_filters(market: BinanceMarketData, binance: FakeBinance) -> None:
    binance.answer = lambda _: binance.reply(EXCHANGE_INFO)

    bitcoin, doge = market.symbols({"DOGEUSDT", "BTCUSDT"})

    assert binance.requests[0].url.params["symbols"] == '["BTCUSDT","DOGEUSDT"]'
    assert (bitcoin.name, bitcoin.base_asset, bitcoin.quote_asset) == ("BTCUSDT", "BTC", "USDT")
    assert bitcoin.trading
    assert bitcoin.filters.price_step == Decimal("0.01")
    assert bitcoin.filters.quantity_step == Decimal("0.00001")
    assert bitcoin.filters.min_notional == Decimal(5)
    assert bitcoin.filters.buy_price_down == Decimal("0.5")
    assert bitcoin.filters.buy_price_up == Decimal("1.2")
    assert bitcoin.filters.sell_price_down == Decimal("0.8")
    assert bitcoin.filters.sell_price_up == Decimal(2)
    assert bitcoin.filters.max_stop_orders == 5
    assert doge.filters.min_notional == Decimal(1)


@pytest.mark.parametrize("change", [{"status": "BREAK"}, {"isSpotTradingAllowed": False}])
def test_a_paused_symbol_is_not_trading(
    market: BinanceMarketData, binance: FakeBinance, change: dict[str, Any]
) -> None:
    binance.answer = lambda _: binance.reply({"symbols": [EXCHANGE_INFO["symbols"][0] | change]})

    assert not market.symbols(["BTCUSDT"])[0].trading


def test_without_names_nothing_is_asked(market: BinanceMarketData, binance: FakeBinance) -> None:
    assert market.symbols([]) == []
    assert binance.requests == []


@pytest.mark.parametrize("status", [418, 429])
def test_waits_as_long_as_binance_says(
    market: BinanceMarketData, binance: FakeBinance, clock: MovableClock, status: int
) -> None:
    binance.answer = lambda _: binance.reply({}, status, **{"Retry-After": "120"})
    with pytest.raises(RateLimitedError) as error:
        market.ping()
    assert error.value.until == RECORDED_AT + timedelta(seconds=120)

    binance.answer = lambda _: binance.reply({})
    clock.time += timedelta(seconds=119)
    with pytest.raises(RateLimitedError):
        market.ping()
    assert len(binance.requests) == 1  # no volvió a preguntar

    clock.time += timedelta(seconds=1)
    market.ping()


def test_waits_a_minute_if_binance_does_not_say(
    market: BinanceMarketData, binance: FakeBinance
) -> None:
    binance.answer = lambda _: binance.reply({}, 429)

    with pytest.raises(RateLimitedError) as error:
        market.ping()

    assert error.value.until == RECORDED_AT + timedelta(seconds=60)


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (400, {"code": -1121, "msg": "Invalid symbol."}, "Invalid symbol"),
        (451, {}, "ubicación"),
        (503, {}, "503"),
        (302, {}, "302"),
    ],
)
def test_error_answers(
    market: BinanceMarketData, binance: FakeBinance, status: int, body: Any, message: str
) -> None:
    binance.answer = lambda _: binance.reply(body, status)

    with pytest.raises(MarketDataError, match=message):
        market.candles("NOEXISTE", Timeframe.H4, START, END)


def test_no_connection(market: BinanceMarketData, binance: FakeBinance) -> None:
    def fail(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectTimeout("sin conexión")

    binance.answer = fail

    with pytest.raises(MarketDataError, match="ConnectTimeout"):
        market.ping()


@pytest.mark.parametrize(
    "rows",
    [
        {"otra": "forma"},
        [[]],
        [KLINES[1], KLINES[0]],
        [KLINES[0], KLINES[0]],
        [[(START - EPOCH) // timedelta(milliseconds=1) - 1, *KLINES[0][1:]]],
        [[KLINES[0][0], 47087.08, *KLINES[0][2:]]],
        [[KLINES[0][0], "1", *KLINES[0][2:]]],
    ],
    ids=["objeto", "vacía", "desorden", "repetida", "anterior", "float", "precio imposible"],
)
def test_untrustworthy_candles_are_rejected(
    market: BinanceMarketData, binance: FakeBinance, rows: Any
) -> None:
    binance.answer = lambda _: binance.reply(rows)

    with pytest.raises(MarketDataError, match="BTCUSDT"):
        market.candles("BTCUSDT", Timeframe.H4, START, END)


def test_a_symbol_without_a_known_filter_is_rejected(
    market: BinanceMarketData, binance: FakeBinance
) -> None:
    raw = EXCHANGE_INFO["symbols"][0]
    filters = [item for item in raw["filters"] if item["filterType"] != "NOTIONAL"]
    binance.answer = lambda _: binance.reply({"symbols": [raw | {"filters": filters}]})

    with pytest.raises(MarketDataError, match="NOTIONAL"):
        market.symbols(["BTCUSDT"])
