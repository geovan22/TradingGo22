"""Modo de operación y nivel de autonomía."""

from dataclasses import dataclass
from enum import StrEnum


class TradingMode(StrEnum):
    BACKTEST = "backtest"
    SHADOW = "shadow"
    DEMO = "demo"
    LIVE = "live"


class Autonomy(StrEnum):
    MANUAL = "manual"
    SEMI = "semi"
    AUTO = "auto"


@dataclass(frozen=True, slots=True)
class ModeDecision:
    mode: TradingMode
    warning: str | None = None


def resolve_mode(*, live_requested: bool, live_confirmed: bool) -> ModeDecision:
    """Dinero real solo con las dos condiciones a la vez; si falta una, demo y aviso."""
    if live_requested and live_confirmed:
        return ModeDecision(TradingMode.LIVE)
    if live_requested:
        return ModeDecision(
            TradingMode.DEMO,
            "TRADING_MODE=live sin LIVE_CONFIRMED=true: se arranca en demo",
        )
    if live_confirmed:
        return ModeDecision(
            TradingMode.DEMO,
            "LIVE_CONFIRMED=true sin TRADING_MODE=live: se arranca en demo",
        )
    return ModeDecision(TradingMode.DEMO)
