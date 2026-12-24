from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from atalayacoin.domain.trading.settings import OperatingSettings


@dataclass(frozen=True, slots=True)
class SettingChange:
    previous: Any
    new: Any


class SettingsRepository(Protocol):
    def load(self) -> OperatingSettings:
        """Lo guardado, o los valores iniciales si aún no se ha cambiado nada."""
        ...

    def save(self, changes: Mapping[str, SettingChange], at: datetime) -> None:
        """Guarda los cambios y los anota en el registro de auditoría, o no hace nada."""
        ...
