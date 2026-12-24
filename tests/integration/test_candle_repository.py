from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.ports.candle_repository import CandleStorageError
from atalayacoin.infrastructure.persistence.candle_repository import (
    SCHEMA,
    ParquetCandleRepository,
)

FOUR = timedelta(hours=4)
START = datetime(2025, 12, 31, 16, tzinfo=UTC)
END = START + 5 * FOUR
CANDLE = Candle(
    open_time=START,
    open=Decimal("0.00001234"),
    high=Decimal("99999999.12345678"),
    low=Decimal("0.00000001"),
    close=Decimal("0.1"),
    volume=Decimal("12345678901234.12345678"),
    quote_volume=Decimal("0.3"),
    taker_buy_volume=Decimal(0),
    trades=527768,
)
CANDLES = [replace(CANDLE, open_time=START + i * FOUR) for i in range(5)]


@pytest.fixture
def repository(tmp_path: Path) -> ParquetCandleRepository:
    return ParquetCandleRepository(tmp_path)


def test_candles_come_back_exact_and_in_order(
    repository: ParquetCandleRepository, tmp_path: Path
) -> None:
    repository.save("BTCUSDT", Timeframe.H4, CANDLES[::-1])

    assert repository.load("BTCUSDT", Timeframe.H4, START, END) == CANDLES
    assert repository.open_times("BTCUSDT", Timeframe.H4, START, END) == [
        candle.open_time for candle in CANDLES
    ]
    files = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*.*"))
    assert files == ["BTCUSDT/4h/2025.parquet", "BTCUSDT/4h/2026.parquet"]


def test_only_the_asked_period(repository: ParquetCandleRepository) -> None:
    repository.save("BTCUSDT", Timeframe.H4, CANDLES)

    found = repository.load("BTCUSDT", Timeframe.H4, START + FOUR, START + 3 * FOUR)

    assert found == CANDLES[1:3]


def test_saving_again_adds_without_repeating(repository: ParquetCandleRepository) -> None:
    repository.save("BTCUSDT", Timeframe.H4, CANDLES[:3])
    changed = replace(CANDLES[2], trades=1)

    repository.save("BTCUSDT", Timeframe.H4, [changed, *CANDLES[3:]])

    found = repository.load("BTCUSDT", Timeframe.H4, START, END)
    assert found == [*CANDLES[:2], changed, *CANDLES[3:]]


def test_pairs_and_timeframes_are_separate(repository: ParquetCandleRepository) -> None:
    repository.save("BTCUSDT", Timeframe.H4, CANDLES)

    assert repository.load("ETHUSDT", Timeframe.H4, START, END) == []
    assert repository.open_times("BTCUSDT", Timeframe.H1, START, END) == []


@pytest.mark.parametrize("symbol", ["../BTCUSDT", "C:", "BTC/USDT", ""])
def test_a_symbol_cannot_leave_the_folder(repository: ParquetCandleRepository, symbol: str) -> None:
    with pytest.raises(ValueError, match="par"):
        repository.save(symbol, Timeframe.H4, CANDLES)
    with pytest.raises(ValueError, match="par"):
        repository.load(symbol, Timeframe.H4, START, END)


def test_a_damaged_file_is_reported_and_not_overwritten(
    repository: ParquetCandleRepository, tmp_path: Path
) -> None:
    repository.save("BTCUSDT", Timeframe.H4, CANDLES)
    path = tmp_path / "BTCUSDT" / "4h" / "2026.parquet"
    path.write_bytes(b"roto")

    with pytest.raises(CandleStorageError, match=r"2026\.parquet"):
        repository.open_times("BTCUSDT", Timeframe.H4, START, END)
    with pytest.raises(CandleStorageError, match=r"2026\.parquet"):
        repository.save("BTCUSDT", Timeframe.H4, CANDLES)
    assert path.read_bytes() == b"roto"


def test_impossible_stored_values_are_reported(
    repository: ParquetCandleRepository, tmp_path: Path
) -> None:
    repository.save("BTCUSDT", Timeframe.H4, CANDLES)
    path = tmp_path / "BTCUSDT" / "4h" / "2026.parquet"
    rows = pq.read_table(path).to_pylist()
    rows[0]["trades"] = -1
    pq.write_table(SCHEMA.empty_table().from_pylist(rows, schema=SCHEMA), path)

    with pytest.raises(CandleStorageError, match="BTCUSDT en 4h"):
        repository.load("BTCUSDT", Timeframe.H4, START, END)


def test_a_failed_write_keeps_what_was_saved(
    repository: ParquetCandleRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository.save("BTCUSDT", Timeframe.H4, CANDLES[:1])

    def fail(_table: object, where: Path, **_options: object) -> None:
        where.write_bytes(b"a medias")
        raise OSError("disco lleno")

    monkeypatch.setattr(pq, "write_table", fail)
    with pytest.raises(OSError, match="disco lleno"):
        repository.save("BTCUSDT", Timeframe.H4, CANDLES[1:2])

    assert repository.load("BTCUSDT", Timeframe.H4, START, END) == CANDLES[:1]
