"""Caso de uso: qué criptos se pueden operar y qué hace falta para cada una."""

import logging
from collections.abc import Collection
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from atalayacoin.domain.market.symbol import Symbol
from atalayacoin.domain.ports.clock import Clock
from atalayacoin.domain.ports.market_data import MarketData
from atalayacoin.domain.ports.settings_repository import SettingsRepository
from atalayacoin.domain.ports.symbol_repository import SymbolRepository
from atalayacoin.domain.risk.minimums import min_capital, min_order
from atalayacoin.domain.trading.settings import OperatingSettings

OPERATING_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT")
FILTERS_LAST = timedelta(days=1)
MIN_DAILY_VOLUME = Decimal(10_000_000)
STOP_DISTANCE = Decimal("0.04")  # un stop amplio en 4h: con uno más cercano hace falta menos

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class SymbolStatus:
    name: str
    trading: bool
    daily_volume_usdt: Decimal
    min_order_usdt: Decimal
    capital_needed_usdt: Decimal
    problems: list[str]
    """Por qué no se puede operar. Vacío si se puede."""


class SymbolCatalog:
    def __init__(
        self,
        market_data: MarketData,
        repository: SymbolRepository,
        settings: SettingsRepository,
        clock: Clock,
    ) -> None:
        self._market_data = market_data
        self._repository = repository
        self._settings = settings
        self._clock = clock

    def refresh(self, names: Collection[str] = OPERATING_SYMBOLS) -> list[Symbol]:
        """Vuelve a pedir los filtros al exchange y los guarda."""
        now = self._clock.now()
        symbols = self._market_data.symbols(names)
        self._repository.save(symbols, now)
        logger.info("Filtros actualizados", extra={"symbols": sorted(names)})
        return symbols

    def symbols(self, names: Collection[str] = OPERATING_SYMBOLS) -> list[Symbol]:
        """Los guardados, si tienen menos de un día. Si no, se vuelven a pedir."""
        saved = self._repository.load(names, self._clock.now() - FILTERS_LAST)
        return saved if len(saved) == len(names) else self.refresh(names)

    def available(self) -> list[SymbolStatus]:
        settings = self._settings.load()
        symbols = {symbol.name: symbol for symbol in self.symbols()}
        volumes = self._market_data.daily_volumes(OPERATING_SYMBOLS)
        return [_status(symbols[name], volumes[name], settings) for name in OPERATING_SYMBOLS]


def _status(symbol: Symbol, volume: Decimal, settings: OperatingSettings) -> SymbolStatus:
    minimum = symbol.filters.min_notional
    order = min_order(minimum)
    capital = min_capital(minimum, STOP_DISTANCE, settings.risk_per_trade)

    problems = []
    if not symbol.trading:
        problems.append("Binance no permite operarlo en este momento")
    if volume < MIN_DAILY_VOLUME:
        problems.append(f"en 24 horas movió menos de {MIN_DAILY_VOLUME} USDT")
    if settings.capital_limit_usdt is None:
        problems.append("falta configurar el capital")
    elif settings.capital_limit_usdt < capital:
        problems.append(f"necesita un capital de {capital} USDT")
    if settings.max_order_usdt is None:
        problems.append("falta configurar el valor máximo por orden")
    elif settings.max_order_usdt < order:
        problems.append(f"necesita un valor máximo por orden de {order} USDT")

    return SymbolStatus(
        name=symbol.name,
        trading=symbol.trading,
        daily_volume_usdt=volume,
        min_order_usdt=order,
        capital_needed_usdt=capital,
        problems=problems,
    )
