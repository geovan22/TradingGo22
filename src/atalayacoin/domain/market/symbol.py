from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class SymbolFilters:
    """Reglas del exchange para las órdenes de un par."""

    price_step: Decimal
    min_price: Decimal
    max_price: Decimal

    quantity_step: Decimal
    min_quantity: Decimal
    max_quantity: Decimal

    min_notional: Decimal
    """Valor mínimo de una orden, en USDT."""

    # Distancia permitida al precio actual: 0,5 y 1,2 significan de la mitad a un 20% más.
    buy_price_down: Decimal
    buy_price_up: Decimal
    sell_price_down: Decimal
    sell_price_up: Decimal

    max_stop_orders: int

    def __post_init__(self) -> None:
        # Con un paso de cero no se puede redondear. Un mínimo de cero sería un dato que falta.
        for name in ("price_step", "quantity_step", "min_notional"):
            value = getattr(self, name)
            if not (value.is_finite() and value > 0):
                raise ValueError(f"{name} debe ser mayor que 0 y es {value}")


@dataclass(frozen=True, slots=True, kw_only=True)
class Symbol:
    name: str
    base_asset: str
    quote_asset: str
    trading: bool
    """Si el exchange permite operarlo en este momento."""
    filters: SymbolFilters
