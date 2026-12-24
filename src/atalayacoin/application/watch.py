"""Caso de uso: elegir qué criptos se siguen, para operar o para entrenar."""

from collections.abc import Collection

from atalayacoin.application.candle_updates import CandleUpdate, CandleUpdates
from atalayacoin.application.symbols import OPERATING_SYMBOLS, SymbolCatalog
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.market.watch import InvalidWatchError, Purpose, WatchConfig
from atalayacoin.domain.ports.market_data import UnknownSymbolError
from atalayacoin.domain.ports.watch_repository import WatchRepository

QUOTE_ASSET = "USDT"


class WatchList:
    def __init__(
        self, catalog: SymbolCatalog, repository: WatchRepository, updates: CandleUpdates
    ) -> None:
        self._catalog = catalog
        self._repository = repository
        self._updates = updates

    def load(self) -> list[tuple[WatchConfig, CandleUpdate | None]]:
        return [
            (config, self._updates.get(config.symbol, config.timeframe))
            for config in self._repository.load()
        ]

    def activate(self, symbols: Collection[str], timeframe: Timeframe, purpose: Purpose) -> None:
        """Todas o ninguna. Al activarlas se descarga su historial."""
        names = list(dict.fromkeys(symbols))
        if purpose is Purpose.TRADING:
            self._check_trading(names)
        else:
            self._check_training(names)
        self._repository.activate(names, timeframe, purpose)
        for name in names:
            self._updates.request(name, timeframe)

    def set_active(self, config_id: int, active: bool) -> bool:
        """Devuelve False si esa configuración no existe."""
        config = next((c for c in self._repository.load() if c.id == config_id), None)
        if config is None:
            return False
        if active:
            self.activate([config.symbol], config.timeframe, config.purpose)
        else:
            self._repository.deactivate(config_id)
        return True

    def update_candles(self) -> None:
        """Pone al día las velas de todas las activas."""
        for config in self._repository.load():
            if config.active:
                self._updates.request(config.symbol, config.timeframe)

    def _check_trading(self, names: Collection[str]) -> None:
        if outside := [name for name in names if name not in OPERATING_SYMBOLS]:
            raise InvalidWatchError(
                f"Para operar solo se admiten {', '.join(OPERATING_SYMBOLS)}."
                f" No está en la lista: {', '.join(outside)}"
            )
        problems = [
            f"{status.name}: {'; '.join(status.problems)}"
            for status in self._catalog.available()
            if status.name in names and status.problems
        ]
        if problems:
            raise InvalidWatchError(". ".join(problems))

    def _check_training(self, names: Collection[str]) -> None:
        try:
            symbols = self._catalog.symbols(names)
        except UnknownSymbolError as error:
            raise InvalidWatchError(f"Binance no tiene alguno: {', '.join(names)}") from error
        if other := [symbol.name for symbol in symbols if symbol.quote_asset != QUOTE_ASSET]:
            raise InvalidWatchError(f"No se compran con {QUOTE_ASSET}: {', '.join(other)}")
