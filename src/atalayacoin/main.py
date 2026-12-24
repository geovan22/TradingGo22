"""Arranque: único lugar donde se unen la configuración, la infraestructura y la API."""

import logging
from functools import partial

import uvicorn
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import Engine, make_url

from atalayacoin.api.app import create_app
from atalayacoin.api.login import LOGOUT_PATH
from atalayacoin.application.candle_updates import CandleUpdates
from atalayacoin.application.candles import CandleSync
from atalayacoin.application.symbols import SymbolCatalog
from atalayacoin.application.watch import WatchList
from atalayacoin.domain.ports.market_data import MarketData, MarketDataError
from atalayacoin.domain.trading.settings import InvalidSettingsError, OperatingSettings
from atalayacoin.infrastructure.binance.archive import BinanceArchive
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData
from atalayacoin.infrastructure.clock import SystemClock
from atalayacoin.infrastructure.config import Settings, load_settings
from atalayacoin.infrastructure.persistence.candle_repository import ParquetCandleRepository
from atalayacoin.infrastructure.persistence.database import build_engine, migration_problem, ping
from atalayacoin.infrastructure.persistence.settings_repository import SqlSettingsRepository
from atalayacoin.infrastructure.persistence.symbol_repository import SqlSymbolRepository
from atalayacoin.infrastructure.persistence.watch_repository import SqlWatchRepository
from atalayacoin.infrastructure.structured_logging import configure_logging
from atalayacoin.ui.app import PATHS, add_ui
from atalayacoin.ui.services import Services

PORT = 8000

logger = logging.getLogger(__name__)


def build_catalog(engine: Engine, market_data: MarketData) -> SymbolCatalog:
    return SymbolCatalog(
        market_data, SqlSymbolRepository(engine), SqlSettingsRepository(engine), SystemClock()
    )


def build_watch_list(engine: Engine, market_data: MarketData, updates: CandleUpdates) -> WatchList:
    return WatchList(build_catalog(engine, market_data), SqlWatchRepository(engine), updates)


def build_app(
    settings: Settings, engine: Engine, market_data: MarketData, updates: CandleUpdates
) -> FastAPI:
    return create_app(
        api_token=settings.api_token.get_secret_value(),
        probes={"database": partial(ping, engine), "binance": market_data.ping},
        settings_repository=SqlSettingsRepository(engine),
        catalog=build_catalog(engine, market_data),
        watch_list=build_watch_list(engine, market_data, updates),
        clock=SystemClock(),
        screens=PATHS,
    )


def load_operating_settings(engine: Engine) -> OperatingSettings:
    if problem := migration_problem(engine):
        raise SystemExit(problem)
    try:
        return SqlSettingsRepository(engine).load()
    except InvalidSettingsError as error:
        raise SystemExit(f"Configuración inválida en la base de datos: {error}") from None


def refresh_filters(catalog: SymbolCatalog) -> None:
    try:
        catalog.refresh()
    except MarketDataError as error:
        # No impide arrancar: se vuelven a pedir cuando hagan falta.
        logger.warning("No se pudieron actualizar los filtros", extra={"reason": str(error)})


def log_startup(settings: Settings, operating: OperatingSettings) -> None:
    decision = settings.mode_decision
    if decision.warning:
        logger.warning(decision.warning)
    if operating.missing_to_trade:
        logger.warning(
            "Falta configurar los montos: no se puede operar",
            extra={"missing": operating.missing_to_trade},
        )
    logger.info(
        "AtalayaCoin arranca",
        extra={
            "mode": decision.mode,
            "autonomy": operating.autonomy,
            "shadow_enabled": operating.shadow_enabled,
            "capital_limit_usdt": operating.capital_limit_usdt,
            "max_order_usdt": operating.max_order_usdt,
            "risk_per_trade": operating.risk_per_trade,
            "database": make_url(settings.database_url.get_secret_value()).render_as_string(),
            "address": f"http://{settings.bind_host}:{PORT}",
        },
    )


def main() -> None:
    try:
        settings = load_settings()
    except ValidationError as error:
        problems = "\n".join(
            f"  - {'.'.join(map(str, e['loc'])).upper()}: {e['msg']}" for e in error.errors()
        )
        raise SystemExit(f"Configuración inválida. Revisar el archivo .env:\n{problems}") from None

    configure_logging(settings.secret_values())
    engine = build_engine(settings.database_url.get_secret_value())
    clock = SystemClock()
    archive, market_data = BinanceArchive(), BinanceMarketData(clock)
    candles = ParquetCandleRepository()
    updates = CandleUpdates(CandleSync(archive, market_data, candles, clock))
    try:
        log_startup(settings, load_operating_settings(engine))
        refresh_filters(build_catalog(engine, market_data))
        watch_list = build_watch_list(engine, market_data, updates)
        watch_list.update_candles()
        app = build_app(settings, engine, market_data, updates)
        add_ui(
            app,
            Services(
                mode=settings.trading_mode,
                settings=SqlSettingsRepository(engine),
                watch_list=watch_list,
                candles=candles,
                clock=clock,
                logout_path=LOGOUT_PATH,
            ),
        )
        uvicorn.run(
            app,
            host=settings.bind_host,
            port=PORT,
            log_config=None,  # uvicorn usa el log de la app, que oculta las claves
            access_log=False,  # el suyo escribe los parámetros de la URL
            server_header=False,
            timeout_graceful_shutdown=5,  # una pestaña abierta no impide cerrar
        )
    finally:
        updates.close()  # antes que las conexiones que usa
        archive.close()
        market_data.close()
        engine.dispose()
