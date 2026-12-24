"""Casos de uso que usan las pantallas. Son los mismos que usa la API."""

from dataclasses import dataclass

from atalayacoin.application.watch import WatchList
from atalayacoin.domain.ports.candle_repository import CandleRepository
from atalayacoin.domain.ports.clock import Clock
from atalayacoin.domain.ports.settings_repository import SettingsRepository
from atalayacoin.domain.trading.mode import TradingMode


@dataclass(frozen=True, slots=True, kw_only=True)
class Services:
    mode: TradingMode
    settings: SettingsRepository
    watch_list: WatchList
    candles: CandleRepository
    clock: Clock
    logout_path: str
    """Adonde se envía el formulario para cerrar la sesión."""
