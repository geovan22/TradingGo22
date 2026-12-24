from dataclasses import dataclass
from enum import StrEnum

from atalayacoin.domain.market.timeframe import Timeframe


class Purpose(StrEnum):
    TRADING = "trading"
    TRAINING = "training"
    """Entrenar el modelo y modo sombra."""


class InvalidWatchError(ValueError):
    """No se puede activar. El mensaje se muestra al usuario."""


@dataclass(frozen=True, slots=True, kw_only=True)
class WatchConfig:
    """Una cripto que se sigue, en una temporalidad y con un fin."""

    id: int
    symbol: str
    timeframe: Timeframe
    purpose: Purpose
    active: bool
