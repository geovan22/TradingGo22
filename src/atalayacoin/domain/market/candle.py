from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal


class InvalidCandleError(ValueError):
    """La vela tiene valores imposibles."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Candle:
    """Vela cerrada."""

    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    quote_volume: Decimal
    """Volumen en la moneda con la que se compra: USDT."""
    taker_buy_volume: Decimal
    """Parte del volumen que fueron compras a mercado."""
    trades: int

    def __post_init__(self) -> None:
        if self.open_time.utcoffset() != timedelta(0):
            raise InvalidCandleError(f"la vela de {self.open_time} no está en UTC")
        prices = (self.open, self.high, self.low, self.close)
        volumes = (self.volume, self.quote_volume, self.taker_buy_volume)
        if not (
            all(value.is_finite() for value in (*prices, *volumes))
            and 0 < self.low <= min(self.open, self.close)
            and max(self.open, self.close) <= self.high
            and 0 <= self.taker_buy_volume <= self.volume
            and self.quote_volume >= 0
            and self.trades >= 0
        ):
            raise InvalidCandleError(f"la vela de {self.open_time} tiene valores imposibles")
