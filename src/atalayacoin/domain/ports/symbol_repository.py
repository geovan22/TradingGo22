from collections.abc import Collection
from datetime import datetime
from typing import Protocol

from atalayacoin.domain.market.symbol import Symbol


class SymbolRepository(Protocol):
    def save(self, symbols: Collection[Symbol], at: datetime) -> None:
        """Los agrega o reemplaza los que ya estaban."""
        ...

    def load(self, names: Collection[str], updated_since: datetime) -> list[Symbol]:
        """Solo los que se actualizaron desde ese momento."""
        ...
