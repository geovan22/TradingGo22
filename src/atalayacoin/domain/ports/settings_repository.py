from collections.abc import Callable
from datetime import datetime
from typing import Protocol

from atalayacoin.domain.trading.settings import OperatingSettings


class SettingsRepository(Protocol):
    def load(self) -> OperatingSettings:
        """Lo guardado, o los valores iniciales si aún no se ha cambiado nada."""
        ...

    def update(
        self, change: Callable[[OperatingSettings], OperatingSettings], at: datetime
    ) -> OperatingSettings:
        """Aplica `change` a lo guardado, anota las diferencias en la auditoría y lo devuelve.

        Todo ocurre en una sola transacción: dos cambios a la vez se aplican uno tras otro.
        """
        ...
