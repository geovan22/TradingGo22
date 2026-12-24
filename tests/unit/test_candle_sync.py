from collections.abc import Collection, Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from atalayacoin.application.candles import CandleSync
from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.gaps import Gap
from atalayacoin.domain.market.symbol import Symbol
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.ports.market_data import MarketDataError

DAY = timedelta(days=1)
NOW = datetime(2026, 12, 24, 6, tzinfo=UTC)
START = datetime(2023, 12, 1, tzinfo=UTC)  # tres años antes, desde el día 1
TODAY = datetime(2026, 12, 24, tzinfo=UTC)
DECEMBER = datetime(2026, 12, 1, tzinfo=UTC)
CANDLE = Candle(
    open_time=START,
    open=Decimal(1),
    high=Decimal(1),
    low=Decimal(1),
    close=Decimal(1),
    volume=Decimal(1),
    quote_volume=Decimal(1),
    taker_buy_volume=Decimal(1),
    trades=1,
)


def days(start: datetime, end: datetime) -> list[datetime]:
    return [start + i * DAY for i in range((end - start) // DAY)]


class FakeExchange:
    """Los archivos y la API, con las velas que cada uno tiene."""

    def __init__(self) -> None:
        self.in_archive = set(days(START, DECEMBER))
        self.in_api = set(days(START, TODAY))
        self.months: list[datetime] = []
        self.asked: list[Gap] = []
        self.broken_month: datetime | None = None

    def month(self, symbol: str, timeframe: Timeframe, first_day: datetime) -> list[Candle]:
        if first_day == self.broken_month:
            raise MarketDataError("sin conexión")
        self.months.append(first_day)
        end = (first_day + 31 * DAY).replace(day=1)
        return candles(self.in_archive & set(days(first_day, end)))

    def candles(
        self, symbol: str, timeframe: Timeframe, start: datetime, end: datetime
    ) -> list[Candle]:
        self.asked.append(Gap(start, end))
        return candles(self.in_api & set(days(start, end)))

    def ping(self) -> None: ...

    def symbols(self, names: Collection[str]) -> list[Symbol]:
        return []

    def daily_volumes(self, names: Collection[str]) -> dict[str, Decimal]:
        return {}


class MemoryRepository:
    def __init__(self) -> None:
        self.saved: dict[datetime, Candle] = {}

    def save(self, symbol: str, timeframe: Timeframe, candles: Collection[Candle]) -> None:
        self.saved |= {candle.open_time: candle for candle in candles}

    def load(
        self, symbol: str, timeframe: Timeframe, start: datetime, end: datetime
    ) -> list[Candle]:
        return [self.saved[opens] for opens in self.open_times(symbol, timeframe, start, end)]

    def open_times(
        self, symbol: str, timeframe: Timeframe, start: datetime, end: datetime
    ) -> list[datetime]:
        return sorted(opens for opens in self.saved if start <= opens < end)


class FixedClock:
    def now(self) -> datetime:
        return NOW


def candles(open_times: Iterable[datetime]) -> list[Candle]:
    return [replace(CANDLE, open_time=opens) for opens in sorted(open_times)]


@pytest.fixture
def exchange() -> FakeExchange:
    return FakeExchange()


@pytest.fixture
def repository() -> MemoryRepository:
    return MemoryRepository()


@pytest.fixture
def sync(exchange: FakeExchange, repository: MemoryRepository) -> CandleSync:
    return CandleSync(exchange, exchange, repository, FixedClock())


def test_whole_months_come_from_the_archive_and_the_rest_from_the_api(
    sync: CandleSync, exchange: FakeExchange, repository: MemoryRepository
) -> None:
    report = sync.run("BTCUSDT", Timeframe.D1)

    assert sorted(repository.saved) == days(START, TODAY)
    assert len(exchange.months) == 36
    assert exchange.asked == [Gap(DECEMBER, TODAY)]
    assert report.added == report.total == len(days(START, TODAY))
    assert (report.first, report.last) == (START, TODAY - DAY)
    assert report.gaps == []


def test_only_new_candles_are_asked(
    sync: CandleSync, exchange: FakeExchange, repository: MemoryRepository
) -> None:
    repository.save("BTCUSDT", Timeframe.D1, candles(days(START, TODAY - 2 * DAY)))

    report = sync.run("BTCUSDT", Timeframe.D1)

    assert exchange.months == []
    assert exchange.asked == [Gap(TODAY - 2 * DAY, TODAY)]
    assert report.added == 2


def test_nothing_is_asked_when_up_to_date(
    sync: CandleSync, exchange: FakeExchange, repository: MemoryRepository
) -> None:
    repository.save("BTCUSDT", Timeframe.D1, candles(days(START, TODAY)))

    assert sync.run("BTCUSDT", Timeframe.D1).added == 0
    assert exchange.months == []
    assert exchange.asked == []


def test_what_the_archive_lacks_is_asked_to_the_api(
    sync: CandleSync, exchange: FakeExchange, repository: MemoryRepository
) -> None:
    november = datetime(2026, 11, 1, tzinfo=UTC)
    hole = datetime(2025, 5, 10, tzinfo=UTC)
    exchange.in_archive -= {hole, *days(november, DECEMBER)}

    report = sync.run("BTCUSDT", Timeframe.D1)

    assert set(exchange.asked) == {
        Gap(hole, hole + DAY),
        Gap(november, DECEMBER),  # el archivo aún no está publicado
        Gap(DECEMBER, TODAY),
    }
    assert report.gaps == []


def test_what_binance_does_not_have_is_reported(sync: CandleSync, exchange: FakeExchange) -> None:
    listed = datetime(2025, 1, 19, tzinfo=UTC)
    outage = datetime(2025, 5, 10, tzinfo=UTC)
    exchange.in_archive = {day for day in exchange.in_archive if day >= listed} - {outage}
    exchange.in_api = {day for day in exchange.in_api if day >= listed} - {outage}

    report = sync.run("BTCUSDT", Timeframe.D1)

    assert report.first == listed  # antes no cotizaba: no es un hueco
    assert report.gaps == [Gap(outage, outage + DAY)]


def test_missing_recent_candles_are_a_gap(sync: CandleSync, exchange: FakeExchange) -> None:
    exchange.in_api -= {TODAY - DAY}

    assert sync.run("BTCUSDT", Timeframe.D1).gaps == [Gap(TODAY - DAY, TODAY)]


def test_a_symbol_without_candles(sync: CandleSync, exchange: FakeExchange) -> None:
    exchange.in_archive, exchange.in_api = set(), set()

    report = sync.run("BTCUSDT", Timeframe.D1)

    assert (report.total, report.first, report.last, report.gaps) == (0, None, None, [])


def test_after_a_failure_it_continues_where_it_stopped(
    sync: CandleSync, exchange: FakeExchange, repository: MemoryRepository
) -> None:
    broken = datetime(2025, 6, 1, tzinfo=UTC)
    exchange.broken_month = broken
    with pytest.raises(MarketDataError):
        sync.run("BTCUSDT", Timeframe.D1)
    assert sorted(repository.saved) == days(START, broken)

    exchange.broken_month = None
    exchange.months.clear()
    report = sync.run("BTCUSDT", Timeframe.D1)

    assert min(exchange.months) == broken
    assert (report.total, report.gaps) == (len(days(START, TODAY)), [])
