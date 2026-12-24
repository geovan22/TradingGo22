"""Descarga el historial de velas o lo pone al día:

uv run python -m atalayacoin.download BTCUSDT ETHUSDT --timeframe 4h
"""

import logging
from argparse import ArgumentParser
from collections.abc import Sequence

from atalayacoin.application.candles import CandleSync
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.ports.candle_repository import CandleStorageError
from atalayacoin.domain.ports.market_data import MarketDataError
from atalayacoin.infrastructure.binance.archive import BinanceArchive
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData
from atalayacoin.infrastructure.clock import SystemClock
from atalayacoin.infrastructure.persistence.candle_repository import ParquetCandleRepository
from atalayacoin.infrastructure.structured_logging import configure_logging

logger = logging.getLogger(__name__)


def download(sync: CandleSync, symbols: Sequence[str], timeframe: Timeframe) -> bool:
    """Un par que falla no detiene a los demás. Devuelve si todos quedaron al día."""
    complete = True
    for symbol in symbols:
        pair = {"symbol": symbol, "timeframe": timeframe}
        logger.info("Buscando velas", extra=pair)
        try:
            report = sync.run(symbol, timeframe)
        except (MarketDataError, CandleStorageError, ValueError) as error:
            logger.error("No se pudo completar", extra=pair | {"reason": str(error)})
            complete = False
            continue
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
    return complete


def main() -> None:
    parser = ArgumentParser(
        prog="python -m atalayacoin.download",
        description="Descarga el historial de velas o lo pone al día.",
    )
    parser.add_argument(
        "symbols", nargs="+", type=str.upper, metavar="PAR", help="por ejemplo, BTCUSDT"
    )
    parser.add_argument("--timeframe", type=Timeframe, choices=list(Timeframe), default="4h")
    options = parser.parse_args()

    configure_logging(())
    clock = SystemClock()
    archive, market_data = BinanceArchive(), BinanceMarketData(clock)
    try:
        sync = CandleSync(archive, market_data, ParquetCandleRepository(), clock)
        complete = download(sync, options.symbols, options.timeframe)
    finally:
        archive.close()
        market_data.close()
    raise SystemExit(0 if complete else 1)


if __name__ == "__main__":
    main()
