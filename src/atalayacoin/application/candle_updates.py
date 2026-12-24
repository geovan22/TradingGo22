"""Descargas de velas en segundo plano, para no hacer esperar a quien las pide."""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from threading import Lock

from atalayacoin.application.candles import CandleSync, SyncReport
from atalayacoin.domain.market.timeframe import Timeframe

logger = logging.getLogger(__name__)


class UpdateState(StrEnum):
    WAITING = "waiting"
    UPDATING = "updating"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True, slots=True, kw_only=True)
class CandleUpdate:
    state: UpdateState
    report: SyncReport | None = None
    """Solo si terminó bien."""
    reason: str | None = None
    """Solo si falló."""


class CandleUpdates:
    """Un par a la vez: cada uno ya pide varios meses en paralelo."""

    def __init__(self, sync: CandleSync) -> None:
        self._sync = sync
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="velas")
        self._lock = Lock()
        self._updates: dict[tuple[str, Timeframe], CandleUpdate] = {}

    def request(self, symbol: str, timeframe: Timeframe) -> None:
        with self._lock:
            current = self._updates.get((symbol, timeframe))
            if current and current.state in (UpdateState.WAITING, UpdateState.UPDATING):
                return
            self._updates[symbol, timeframe] = CandleUpdate(state=UpdateState.WAITING)
        self._pool.submit(self._run, symbol, timeframe)

    def get(self, symbol: str, timeframe: Timeframe) -> CandleUpdate | None:
        """El último intento desde que arrancó la app."""
        with self._lock:
            return self._updates.get((symbol, timeframe))

    def close(self) -> None:
        """Termina el par en curso y olvida los que esperan: al arrancar se piden de nuevo."""
        self._pool.shutdown(cancel_futures=True)

    def _run(self, symbol: str, timeframe: Timeframe) -> None:
        self._set(symbol, timeframe, CandleUpdate(state=UpdateState.UPDATING))
        try:
            report = self._sync.run(symbol, timeframe)
        except Exception as error:  # nadie más vería el fallo de un hilo aparte
            logger.exception(
                "No se pudieron actualizar las velas",
                extra={"symbol": symbol, "timeframe": timeframe},
            )
            update = CandleUpdate(state=UpdateState.FAILED, reason=str(error))
        else:
            update = CandleUpdate(state=UpdateState.READY, report=report)
        self._set(symbol, timeframe, update)

    def _set(self, symbol: str, timeframe: Timeframe, update: CandleUpdate) -> None:
        with self._lock:
            self._updates[symbol, timeframe] = update
