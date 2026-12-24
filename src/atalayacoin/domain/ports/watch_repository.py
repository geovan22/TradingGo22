from collections.abc import Collection
from typing import Protocol

from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.market.watch import Purpose, WatchConfig


class WatchRepository(Protocol):
    def load(self) -> list[WatchConfig]:
        """Todas, también las inactivas, en el orden en que se crearon."""
        ...

    def activate(self, symbols: Collection[str], timeframe: Timeframe, purpose: Purpose) -> None:
        """Crea las que falten y activa las que ya existían."""
        ...

    def deactivate(self, config_id: int) -> None: ...
