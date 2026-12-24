from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from atalayacoin.domain.market.timeframe import Timeframe


@dataclass(frozen=True, slots=True)
class Gap:
    """Faltan las velas que abren desde `start` y antes de `end`."""

    start: datetime
    end: datetime


def find_gaps(
    open_times: Iterable[datetime], timeframe: Timeframe, start: datetime, end: datetime
) -> list[Gap]:
    """Lo que falta entre `start` y `end`. Falla si hay velas repetidas, en desorden o fuera."""
    gaps = []
    expected = start
    for opens in open_times:
        if not expected <= opens < end or timeframe.open_time(opens) != opens:
            raise ValueError(f"la vela de {opens} está repetida, en desorden o fuera de lugar")
        if opens > expected:
            gaps.append(Gap(expected, opens))
        expected = opens + timeframe.duration
    if expected < end:
        gaps.append(Gap(expected, end))
    return gaps
