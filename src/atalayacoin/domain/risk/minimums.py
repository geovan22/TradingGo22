"""Lo mínimo para operar un par, según el valor mínimo por orden que exige el exchange."""

from decimal import ROUND_UP, Decimal

# Tras la comisión, el redondeo y la caída hasta el stop, lo comprado debe seguir por encima del
# mínimo: si no, no se podría vender.
MARGIN = Decimal("1.2")
CENT = Decimal("0.01")


def min_order(min_notional: Decimal) -> Decimal:
    return (min_notional * MARGIN).quantize(CENT, ROUND_UP)


def min_capital(min_notional: Decimal, stop_distance: Decimal, risk_per_trade: Decimal) -> Decimal:
    """Capital con el que esa orden mínima arriesga justo lo permitido por operación."""
    return (min_notional * MARGIN * stop_distance / risk_per_trade).quantize(CENT, ROUND_UP)
