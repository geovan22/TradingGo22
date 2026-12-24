"""Caso de uso: tener al día el historial de velas de un par."""

import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta

from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.gaps import Gap, find_gaps
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.ports.candle_archive import CandleArchive
from atalayacoin.domain.ports.candle_repository import CandleRepository
from atalayacoin.domain.ports.clock import Clock
from atalayacoin.domain.ports.market_data import MarketData

HISTORY_YEARS = 3
MONTHS_AT_ONCE = 8  # casi todo el tiempo se va en esperar a la red

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class SyncReport:
    added: int
    total: int
    """Velas guardadas del periodo."""
    first: datetime | None
    """Primera vela. Si es posterior al inicio del periodo, el par aún no cotizaba."""
    last: datetime | None
    gaps: list[Gap]
    """Huecos posteriores a la primera vela. Se le preguntó a Binance y no tiene esas velas."""


class CandleSync:
    def __init__(
        self,
        archive: CandleArchive,
        market_data: MarketData,
        repository: CandleRepository,
        clock: Clock,
    ) -> None:
        self._archive = archive
        self._market_data = market_data
        self._repository = repository
        self._clock = clock

    def run(self, symbol: str, timeframe: Timeframe) -> SyncReport:
        """Pide solo lo que falta. Si se interrumpe, la próxima vez sigue donde quedó."""
        pair = {"symbol": symbol, "timeframe": timeframe}
        logger.info("Buscando velas", extra=pair)
        end = timeframe.closed_until(self._clock.now())
        start = _month_start(end).replace(year=end.year - HISTORY_YEARS)

        before = self._repository.open_times(symbol, timeframe, start, end)
        gaps = find_gaps(before, timeframe, start, end)
        pieces = [piece for gap in gaps for piece in _by_month(gap)]
        with ThreadPoolExecutor(MONTHS_AT_ONCE) as pool:
            # Llegan en orden. Si uno falla, se cancelan los que no han empezado.
            for candles in pool.map(lambda piece: self._fetch(symbol, timeframe, piece), pieces):
                if candles:
                    self._repository.save(symbol, timeframe, candles)

        after = self._repository.open_times(symbol, timeframe, start, end)
        report = SyncReport(
            added=len(after) - len(before),
            total=len(after),
            first=after[0] if after else None,
            last=after[-1] if after else None,
            gaps=find_gaps(after, timeframe, after[0], end) if after else [],
        )
        logger.info(
            "Velas al día",
            extra=pair
            | {
                "added": report.added,
                "total": report.total,
                "first": report.first,
                "last": report.last,
                "gaps": [f"{gap.start} a {gap.end}" for gap in report.gaps],
            },
        )
        return report

    def _fetch(self, symbol: str, timeframe: Timeframe, piece: Gap) -> list[Candle]:
        """Un mes entero sale de los archivos. Lo que no esté en ellos, de la API."""
        candles: list[Candle] = []
        if piece == _month_of(piece.start):
            candles = self._archive.month(symbol, timeframe, piece.start)
        missing = find_gaps(
            [candle.open_time for candle in candles], timeframe, piece.start, piece.end
        )
        for gap in missing:
            candles = candles + self._market_data.candles(symbol, timeframe, gap.start, gap.end)
        return candles


def _by_month(gap: Gap) -> Iterator[Gap]:
    start = gap.start
    while start < gap.end:
        end = min(_month_of(start).end, gap.end)
        yield Gap(start, end)
        start = end


def _month_of(moment: datetime) -> Gap:
    start = _month_start(moment)
    return Gap(start, _month_start(start + timedelta(days=31)))


def _month_start(moment: datetime) -> datetime:
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
