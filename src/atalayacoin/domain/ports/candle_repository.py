from collections.abc import Collection
from datetime import datetime
from typing import Protocol

from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.timeframe import Timeframe


class CandleStorageError(Exception):
    """Las velas guardadas no se pueden leer o no son de fiar."""


class CandleRepository(Protocol):
    def save(self, symbol: str, timeframe: Timeframe, candles: Collection[Candle]) -> None:
        """Las agrega a las guardadas. Si una ya estaba, la reemplaza."""
        ...

    def load(
        self, symbol: str, timeframe: Timeframe, start: datetime, end: datetime
    ) -> list[Candle]:
        """Velas que abren desde `start` y antes de `end`, en orden. Puede haber huecos."""
        ...

    def open_times(
        self, symbol: str, timeframe: Timeframe, start: datetime, end: datetime
    ) -> list[datetime]:
        """Solo las aperturas: mucho más rápido que leer las velas completas."""
        ...
