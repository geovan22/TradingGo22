"""Velas tal como las envía Binance: igual en la API y en los archivos masivos."""

from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.timeframe import EPOCH, Timeframe

MILLISECOND = timedelta(milliseconds=1)
MICROSECOND = timedelta(microseconds=1)

# Lo que puede fallar al leer una respuesta con otra forma.
UNEXPECTED = (ArithmeticError, LookupError, TypeError, ValueError)


def read_candles(
    rows: Iterable[Sequence[Any]],
    timeframe: Timeframe,
    start: datetime,
    end: datetime,
    closed_until: datetime,
) -> Iterator[Candle]:
    """Velas cerradas. Falla si alguna está repetida, en desorden o fuera de lo pedido."""
    for row in rows:
        opens = _open_time(int(row[0]))
        if not start <= opens < end or timeframe.open_time(opens) != opens:
            raise ValueError(f"la vela de {opens} está repetida o fuera de lo pedido")
        start = opens + timeframe.duration
        if opens < closed_until:
            yield _to_candle(opens, row)


def to_decimal(value: object) -> Decimal:
    # Binance envía los decimales como texto. Un número habría pasado por float.
    if not isinstance(value, str):
        raise TypeError(f"se esperaba un decimal como texto y llegó {value!r}")
    return Decimal(value)


def _open_time(value: int) -> datetime:
    # Los archivos pasaron de milisegundos (13 cifras) a microsegundos (16) en 2025.
    return EPOCH + value * (MILLISECOND if value < 10**14 else MICROSECOND)


def _to_candle(open_time: datetime, row: Sequence[Any]) -> Candle:
    return Candle(
        open_time=open_time,
        open=to_decimal(row[1]),
        high=to_decimal(row[2]),
        low=to_decimal(row[3]),
        close=to_decimal(row[4]),
        volume=to_decimal(row[5]),
        quote_volume=to_decimal(row[7]),
        trades=int(row[8]),
        taker_buy_volume=to_decimal(row[9]),
    )
