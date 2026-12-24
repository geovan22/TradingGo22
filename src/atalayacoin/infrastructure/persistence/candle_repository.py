"""Velas en Parquet: un archivo por par, temporalidad y año."""

import os
from collections.abc import Collection
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from atalayacoin.domain.market.candle import Candle, InvalidCandleError
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.ports.candle_repository import CandleStorageError

CANDLES_DIR = Path("data/candles")

_DECIMAL = pa.decimal128(38, 18)  # como el dinero en la base de datos
SCHEMA = pa.schema(
    {
        "open_time": pa.timestamp("us", tz="UTC"),
        "open": _DECIMAL,
        "high": _DECIMAL,
        "low": _DECIMAL,
        "close": _DECIMAL,
        "volume": _DECIMAL,
        "quote_volume": _DECIMAL,
        "taker_buy_volume": _DECIMAL,
        "trades": pa.int64(),
    }
)


class ParquetCandleRepository:
    def __init__(self, directory: Path = CANDLES_DIR) -> None:
        self._directory = directory
        # Dos guardados a la vez perderían velas, y Windows no deja reemplazar un archivo que
        # se está leyendo.
        self._lock = Lock()

    def save(self, symbol: str, timeframe: Timeframe, candles: Collection[Candle]) -> None:
        folder = self._folder(symbol, timeframe)
        for year in sorted({candle.open_time.year for candle in candles}):
            rows = [candle for candle in candles if candle.open_time.year == year]
            new = pa.table(
                {name: [getattr(candle, name) for candle in rows] for name in SCHEMA.names},
                schema=SCHEMA,
            )
            with self._lock:
                self._merge(folder / f"{year}.parquet", new)

    def load(
        self, symbol: str, timeframe: Timeframe, start: datetime, end: datetime
    ) -> list[Candle]:
        table = self._read(symbol, timeframe, start, end, SCHEMA.names)
        try:
            return [Candle(**row) for row in table.to_pylist()]
        except InvalidCandleError as error:
            raise CandleStorageError(f"{symbol} en {timeframe}: {error}") from error

    def open_times(
        self, symbol: str, timeframe: Timeframe, start: datetime, end: datetime
    ) -> list[datetime]:
        table = self._read(symbol, timeframe, start, end, ["open_time"])
        times: list[datetime] = table["open_time"].to_pylist()
        return times

    def _folder(self, symbol: str, timeframe: Timeframe) -> Path:
        if not symbol.isalnum():  # con "../" se saldría de la carpeta
            raise ValueError(f"{symbol!r} no es el nombre de un par")
        return self._directory / symbol / timeframe

    def _merge(self, path: Path, new: pa.Table) -> None:
        if path.exists():
            old = _read_file(path, SCHEMA.names)
            repeated = pc.is_in(old["open_time"], value_set=new["open_time"])
            new = pa.concat_tables([old.filter(pc.invert(repeated)), new])
        path.parent.mkdir(parents=True, exist_ok=True)
        # Se escribe aparte y se reemplaza de una vez: un corte no deja el archivo a medias.
        temporary = path.with_suffix(".tmp")
        pq.write_table(new.sort_by("open_time"), temporary, compression="zstd")
        os.replace(temporary, path)

    def _read(
        self,
        symbol: str,
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
        columns: list[str],
    ) -> pa.Table:
        folder = self._folder(symbol, timeframe)
        years = range(start.year, end.year + 1)
        with self._lock:
            tables = [
                _read_file(path, columns)
                for year in years
                if (path := folder / f"{year}.parquet").exists()
            ]
        if not tables:
            return SCHEMA.empty_table().select(columns)
        table = pa.concat_tables(tables)
        opens = table["open_time"]
        inside = pc.and_(
            pc.greater_equal(opens, pa.scalar(start.astimezone(UTC), opens.type)),
            pc.less(opens, pa.scalar(end.astimezone(UTC), opens.type)),
        )
        return table.filter(inside)


def _read_file(path: Path, columns: list[str]) -> pa.Table:
    expected = pa.schema([SCHEMA.field(name) for name in columns])
    try:
        return pq.read_table(path, columns=columns).cast(expected)
    except (pa.ArrowException, OSError, ValueError, KeyError) as error:
        raise CandleStorageError(
            f"No se puede leer {path}. Al borrarlo se vuelve a descargar"
        ) from error
