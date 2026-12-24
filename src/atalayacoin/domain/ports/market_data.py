from collections.abc import Collection
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.symbol import Symbol
from atalayacoin.domain.market.timeframe import Timeframe


class MarketDataError(Exception):
    """No se pudieron obtener los datos, o no son de fiar."""


class UnknownSymbolError(MarketDataError):
    """El exchange no tiene alguno de los pares pedidos."""


class RateLimitedError(MarketDataError):
    """El exchange pidió esperar. Hasta `until` no se le envía nada más."""

    def __init__(self, until: datetime) -> None:
        super().__init__(f"Binance pidió esperar hasta {until:%Y-%m-%d %H:%M:%S} UTC")
        self.until = until


class MarketData(Protocol):
    def ping(self) -> None:
        """Lanza `MarketDataError` si el exchange no responde."""
        ...

    def symbols(self, names: Collection[str]) -> list[Symbol]:
        """Falla si alguno no existe."""
        ...

    def daily_volumes(self, names: Collection[str]) -> dict[str, Decimal]:
        """USDT negociados en las últimas 24 horas. Falla si alguno no existe."""
        ...

    def candles(
        self, symbol: str, timeframe: Timeframe, start: datetime, end: datetime
    ) -> list[Candle]:
        """Velas ya cerradas que abren desde `start` y antes de `end`, en orden.

        Puede haber huecos: no se inventan velas.
        """
        ...
