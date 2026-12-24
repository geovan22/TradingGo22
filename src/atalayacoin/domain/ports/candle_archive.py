from datetime import datetime
from typing import Protocol

from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.timeframe import Timeframe


class CandleArchive(Protocol):
    def month(self, symbol: str, timeframe: Timeframe, first_day: datetime) -> list[Candle]:
        """Velas de un mes ya terminado, en orden.

        Vacío si el mes no está publicado o su archivo no es de fiar. Lanza `MarketDataError` si
        no se pudo consultar.
        """
        ...
