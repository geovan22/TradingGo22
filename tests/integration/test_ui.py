"""Las pantallas, con un usuario simulado y sin navegador."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing import User
from nicegui.testing.user_simulation import user_simulation
from sqlalchemy import Engine

from atalayacoin import main
from atalayacoin.application.candle_updates import CandleUpdates
from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.market.watch import Purpose
from atalayacoin.domain.ports.market_data import MarketDataError
from atalayacoin.domain.trading.mode import Autonomy, TradingMode
from atalayacoin.domain.trading.settings import OperatingSettings
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData
from atalayacoin.infrastructure.persistence.candle_repository import ParquetCandleRepository
from atalayacoin.infrastructure.persistence.settings_repository import SqlSettingsRepository
from atalayacoin.ui.app import add_pages
from atalayacoin.ui.services import Services
from tests.fakes import RECORDED_AT, FakeSync, MovableClock

pytestmark = pytest.mark.anyio
FOUR = timedelta(hours=4)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def candles(tmp_path: Path) -> ParquetCandleRepository:
    return ParquetCandleRepository(tmp_path / "candles")


@pytest.fixture
def settings(engine: Engine) -> SqlSettingsRepository:
    repository = SqlSettingsRepository(engine)
    amounts = OperatingSettings(capital_limit_usdt=Decimal(24), max_order_usdt=Decimal(6))
    repository.update(lambda _: amounts, RECORDED_AT)
    return repository


@pytest.fixture
def services(
    engine: Engine,
    market: BinanceMarketData,
    updates: CandleUpdates,
    candles: ParquetCandleRepository,
    settings: SqlSettingsRepository,
    clock: MovableClock,
) -> Services:
    return Services(
        mode=TradingMode.DEMO,
        settings=settings,
        watch_list=main.build_watch_list(engine, market, updates),
        candles=candles,
        clock=clock,
        logout_path="/logout",
    )


@pytest.fixture
async def user(services: Services) -> AsyncIterator[User]:
    async with user_simulation() as user:
        add_pages(services)
        yield user


def save_candles(repository: ParquetCandleRepository, symbol: str, close: str) -> None:
    last = Timeframe.H4.closed_until(RECORDED_AT) - FOUR
    price = Decimal(close)
    repository.save(
        symbol,
        Timeframe.H4,
        [
            Candle(
                open_time=last - i * FOUR,
                open=price,
                high=price,
                low=price,
                close=price,
                volume=Decimal(1),
                quote_volume=price,
                taker_buy_volume=Decimal(1),
                trades=1,
            )
            for i in (0, 1, 3)
        ],
    )


async def eventually(user: User, text: str) -> None:
    await user.should_see(text, retries=30)


def switch(user: User, symbol: str) -> ui.switch:
    return next(iter(user.find(kind=ui.switch, marker=f"active-{symbol}").elements))


async def test_home_leads_to_the_analysis(user: User) -> None:
    await user.open("/")
    await user.should_see("Criptos para operar")
    await user.should_see("DEMO · dinero ficticio")
    await user.should_not_see("REAL")


async def test_activating_downloads_and_draws(
    user: User, sync: FakeSync, candles: ParquetCandleRepository
) -> None:
    await user.open("/analisis")
    await user.should_see("Activa BTC para descargar su historial")
    sync.release.clear()

    user.find(marker="active-BTCUSDT").click()
    await eventually(user, "Descargando. Aquí aparecerán sus velas")
    save_candles(candles, "BTCUSDT", "48363.15")
    sync.release.set()

    await eventually(user, "48,363.15 USDT")
    await user.should_see("3 velas cerradas · Velas que Binance no tiene: 23/12/2026 10:00 (1)")
    await user.should_see(kind=ui.echart)
    assert sync.asked == [("BTCUSDT", Timeframe.H4)]


async def test_what_is_active_depends_on_the_timeframe(user: User, services: Services) -> None:
    await user.open("/analisis")
    user.find(marker="active-ETHUSDT").click()
    await eventually(user, "Al día · 5 velas")

    toggle = next(iter(user.find(kind=ui.toggle, marker="timeframe").elements))
    toggle.set_value(Timeframe.D1)
    await eventually(user, "BTC en 1d")
    assert not switch(user, "ETHUSDT").value

    toggle.set_value(Timeframe.H4)
    await eventually(user, "BTC en 4h")
    assert switch(user, "ETHUSDT").value

    user.find(marker="active-ETHUSDT").click()
    await asyncio.sleep(0.3)
    assert [config.active for config, _ in services.watch_list.load()] == [False]


async def test_choosing_another_pair_draws_it(user: User, candles: ParquetCandleRepository) -> None:
    save_candles(candles, "DOGEUSDT", "0.04955")
    await user.open("/analisis")

    user.find(marker="show-DOGEUSDT").click()

    await eventually(user, "0.04955 USDT")


async def test_the_first_active_pair_is_shown(user: User, services: Services) -> None:
    services.watch_list.activate(["SOLUSDT"], Timeframe.H4, Purpose.TRADING)

    await user.open("/analisis")

    await eventually(user, "SOL en 4h")


async def test_a_pair_that_cannot_be_traded_stays_inactive(
    user: User, settings: SqlSettingsRepository
) -> None:
    settings.update(lambda _: OperatingSettings(), RECORDED_AT)
    await user.open("/analisis")

    user.find(marker="active-BTCUSDT").click()

    await eventually(user, "falta configurar el capital")
    assert not switch(user, "BTCUSDT").value


async def test_a_failed_download_says_why(user: User, sync: FakeSync) -> None:
    sync.error = MarketDataError("sin conexión")
    await user.open("/analisis")

    user.find(marker="active-BTCUSDT").click()

    await eventually(user, "No se pudo descargar: sin conexión")


async def test_a_damaged_file_is_explained(
    user: User, candles: ParquetCandleRepository, tmp_path: Path
) -> None:
    save_candles(candles, "BTCUSDT", "1")
    (tmp_path / "candles" / "BTCUSDT" / "4h" / "2026.parquet").write_bytes(b"roto")

    await user.open("/analisis")

    await eventually(user, "Al borrarlo se vuelve a descargar")


def write(user: User, marker: str, text: str) -> None:
    next(iter(user.find(kind=ui.input, marker=marker).elements)).set_value(text)


async def test_settings_are_saved(user: User, settings: SqlSettingsRepository) -> None:
    await user.open("/ajustes")
    write(user, "capital", "30.5")
    write(user, "risk", "0.5")
    next(iter(user.find(kind=ui.radio, marker="autonomy").elements)).set_value(Autonomy.SEMI)

    user.find("Guardar").click()

    await eventually(user, "Ajustes guardados")
    assert settings.load() == OperatingSettings(
        capital_limit_usdt=Decimal("30.5"),
        max_order_usdt=Decimal(6),
        risk_per_trade=Decimal("0.005"),
        autonomy=Autonomy.SEMI,
    )


@pytest.mark.parametrize(
    ("marker", "text", "message"),
    [
        ("capital", "50,5", "usa punto"),
        ("risk", "5", "risk_per_trade"),
        ("risk", "", "Falta el riesgo"),
        ("max-order", "-1", "max_order_usdt"),
    ],
)
async def test_invalid_settings_change_nothing(
    user: User, settings: SqlSettingsRepository, marker: str, text: str, message: str
) -> None:
    before = settings.load()
    await user.open("/ajustes")
    write(user, marker, text)

    user.find("Guardar").click()

    await eventually(user, message)
    assert settings.load() == before


async def test_missing_amounts_are_warned(user: User) -> None:
    await user.open("/ajustes")
    await user.should_not_see("Sin ellos no se puede operar")
    write(user, "capital", "")

    user.find("Guardar").click()

    await eventually(user, "Sin ellos no se puede operar")


async def test_with_real_money_every_screen_says_so(services: Services) -> None:
    async with user_simulation() as user:
        add_pages(replace(services, mode=TradingMode.LIVE))
        for path in ("/analisis", "/ajustes"):
            await user.open(path)
            await user.should_see("REAL · Operas con dinero real")
            await user.should_not_see("DEMO")
