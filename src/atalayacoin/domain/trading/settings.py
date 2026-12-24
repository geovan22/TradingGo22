"""Configuración de operación. Se guarda en la base de datos y se cambia desde la app."""

from dataclasses import dataclass
from decimal import Decimal

from atalayacoin.domain.trading.mode import Autonomy

MAX_RISK_PER_TRADE = Decimal("0.02")
MAX_AMOUNT_USDT = Decimal("1000000000")
DECIMALS = 8  # los que admite Binance


class InvalidSettingsError(ValueError):
    """Un valor no está permitido. El mensaje se muestra al usuario."""


@dataclass(frozen=True, slots=True, kw_only=True)
class OperatingSettings:
    """Los montos no tienen valor inicial: sin ellos no se puede operar."""

    autonomy: Autonomy = Autonomy.MANUAL
    shadow_enabled: bool = True
    capital_limit_usdt: Decimal | None = None
    max_order_usdt: Decimal | None = None
    risk_per_trade: Decimal = Decimal("0.01")
    telegram_chat_id: int | None = None

    def __post_init__(self) -> None:
        if self.capital_limit_usdt is not None:
            _check_range("capital_limit_usdt", self.capital_limit_usdt, MAX_AMOUNT_USDT)
        if self.max_order_usdt is not None:
            _check_range("max_order_usdt", self.max_order_usdt, MAX_AMOUNT_USDT)
        _check_range("risk_per_trade", self.risk_per_trade, MAX_RISK_PER_TRADE)
        # Los grupos tienen un número negativo: allí cualquiera podría dar órdenes al bot.
        chat = self.telegram_chat_id
        if chat is not None and not (type(chat) is int and 0 < chat < 2**52):
            raise InvalidSettingsError("telegram_chat_id debe ser el de un chat personal")

    @property
    def missing_to_trade(self) -> tuple[str, ...]:
        amounts = {
            "capital_limit_usdt": self.capital_limit_usdt,
            "max_order_usdt": self.max_order_usdt,
        }
        return tuple(name for name, value in amounts.items() if value is None)


def _check_range(name: str, value: Decimal, maximum: Decimal) -> None:
    if not value.is_finite() or not 0 < value <= maximum:
        raise InvalidSettingsError(f"{name} debe ser mayor que 0 y como máximo {maximum}")
    if value != round(value, DECIMALS):
        raise InvalidSettingsError(f"{name} admite hasta {DECIMALS} decimales")
