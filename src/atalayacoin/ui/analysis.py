"""Pantalla de Análisis: elegir criptos y temporalidad, y ver sus velas."""

from datetime import timedelta
from enum import Enum

from nicegui import run, ui
from nicegui.events import ValueChangeEventArguments

from atalayacoin.application.candle_updates import CandleUpdate, UpdateState
from atalayacoin.application.symbols import OPERATING_SYMBOLS
from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.gaps import Gap, find_gaps
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.market.watch import InvalidWatchError, Purpose, WatchConfig
from atalayacoin.domain.ports.candle_repository import CandleStorageError
from atalayacoin.domain.ports.market_data import MarketDataError
from atalayacoin.ui.chart import candle_chart, moment
from atalayacoin.ui.layout import ACCENT, show_error
from atalayacoin.ui.services import Services

LAST_ROWS = 20
GAPS_SHOWN = 5


class Period(Enum):
    MONTH = ("1 mes", timedelta(days=30))
    HALF_YEAR = ("6 meses", timedelta(days=182))
    TWO_YEARS = ("2 años", timedelta(days=730))

    def __init__(self, label: str, length: timedelta) -> None:
        self.label = label
        self.length = length


def describe(config: WatchConfig | None, update: CandleUpdate | None) -> str:
    """Estado de una cripto, en pocas palabras."""
    if config is None or not config.active:
        return "Inactiva"
    if update is None:
        return "Activa"
    if update.report is not None:
        return f"Al día · {update.report.total:,} velas"
    if update.state is UpdateState.FAILED:
        return f"No se pudo descargar: {update.reason}"
    return "Descargando" if update.state is UpdateState.UPDATING else "En espera"


def describe_gaps(gaps: list[Gap], timeframe: Timeframe) -> str:
    if not gaps:
        return "Sin huecos"
    shown = [
        f"{moment(gap.start, timeframe)} ({(gap.end - gap.start) // timeframe.duration})"
        for gap in gaps[:GAPS_SHOWN]
    ]
    more = f" y {len(gaps) - GAPS_SHOWN} más" if len(gaps) > GAPS_SHOWN else ""
    return f"Velas que Binance no tiene: {', '.join(shown)}{more}"


class AnalysisScreen:
    """Una por cada pestaña abierta: guarda lo que se eligió en ella."""

    def __init__(self, services: Services) -> None:
        self._services = services
        self._symbol = OPERATING_SYMBOLS[0]
        self._timeframe = Timeframe.H4
        self._period = Period.HALF_YEAR
        self._pairs: dict[str, tuple[WatchConfig, CandleUpdate | None]] = {}
        self._drawn: CandleUpdate | None = None
        self._names: dict[str, ui.button] = {}
        self._states: dict[str, ui.label] = {}
        self._switches: dict[str, ui.switch] = {}

    async def build(self) -> None:
        with ui.row().classes("w-full items-center justify-between gap-3"):
            ui.label("Análisis").classes("text-2xl font-semibold")
            ui.toggle(
                {timeframe: timeframe.value for timeframe in Timeframe},
                value=self._timeframe,
                on_change=self._choose_timeframe,
            ).props('no-caps toggle-text-color=ink aria-label="Temporalidad"').mark("timeframe")

        with ui.element("div").classes("w-full grid gap-4 md:grid-cols-[1fr_20rem] items-start"):
            with ui.column().classes("panel w-full p-4 gap-3 min-w-0"):
                ui.toggle(
                    {period: period.label for period in Period},
                    value=self._period,
                    on_change=self._choose_period,
                ).props(
                    'no-caps dense toggle-text-color=ink padding="4px 12px" aria-label="Periodo"'
                ).mark("period")
                self._loading = ui.linear_progress(show_value=False).props("indeterminate")
                self._chart = ui.column().classes("w-full gap-3")
            with ui.column().classes("panel w-full p-4 gap-1"):
                ui.label("Criptos para operar").classes("font-semibold")
                ui.label("Al activar una se descarga su historial.").classes("muted text-sm")
                for symbol in OPERATING_SYMBOLS:
                    self._add_pair(symbol)

        await self._refresh()
        if active := [name for name, (config, _) in self._pairs.items() if config.active]:
            self._symbol = active[0]
            self._mark_chosen()
        await self._draw()
        ui.timer(1, self._follow, immediate=False)

    def _add_pair(self, symbol: str) -> None:
        async def choose() -> None:
            self._symbol = symbol
            self._mark_chosen()
            await self._draw()

        async def switch(event: ValueChangeEventArguments[bool | None]) -> None:
            await self._set_active(symbol, bool(event.value))

        name = symbol.removesuffix("USDT")
        with ui.row().classes("w-full items-center justify-between no-wrap gap-2"):
            with ui.column().classes("gap-0 min-w-0"):
                self._names[symbol] = (
                    ui.button(name, on_click=choose, color=None)
                    .props("flat dense no-caps")
                    .classes("font-semibold")
                    .mark(f"show-{symbol}")
                )
                self._states[symbol] = ui.label().classes("muted text-sm pl-1 break-words")
            self._switches[symbol] = (
                ui.switch(on_change=switch)
                .props(f'aria-label="Activar {name}"')
                .mark(f"active-{symbol}")
            )

    async def _choose_timeframe(self, event: ValueChangeEventArguments[Timeframe]) -> None:
        self._timeframe = Timeframe(event.value)
        await self._refresh()
        await self._draw()

    async def _choose_period(self, event: ValueChangeEventArguments[Period]) -> None:
        self._period = event.value
        await self._draw()

    async def _set_active(self, symbol: str, active: bool) -> None:
        config, _ = self._pairs.get(symbol, (None, None))
        if active == bool(config and config.active):
            return  # el interruptor solo se puso igual que lo guardado
        watch_list = self._services.watch_list
        try:
            if active:
                await run.io_bound(watch_list.activate, [symbol], self._timeframe, Purpose.TRADING)
            elif config:
                await run.io_bound(watch_list.set_active, config.id, False)
        except (InvalidWatchError, MarketDataError) as error:
            show_error(str(error))
        await self._follow()

    async def _follow(self) -> None:
        """Mientras se descarga, muestra el avance y dibuja las velas al terminar."""
        await self._refresh()
        _, update = self._pairs.get(self._symbol, (None, None))
        if update is not self._drawn:
            await self._draw()

    async def _refresh(self) -> None:
        loaded = await run.io_bound(self._services.watch_list.load)
        self._pairs = {
            config.symbol: (config, update)
            for config, update in loaded
            if config.timeframe is self._timeframe and config.purpose is Purpose.TRADING
        }
        for symbol, switch in self._switches.items():
            config, update = self._pairs.get(symbol, (None, None))
            self._states[symbol].set_text(describe(config, update))
            switch.set_value(bool(config and config.active))
        self._mark_chosen()

    def _mark_chosen(self) -> None:
        for symbol, button in self._names.items():
            chosen = symbol == self._symbol
            button.style(f"color: {ACCENT if chosen else 'inherit'}")
            button.props(f"aria-pressed={'true' if chosen else 'false'}")

    async def _draw(self) -> None:
        symbol, timeframe, period = chosen = (self._symbol, self._timeframe, self._period)
        config, self._drawn = self._pairs.get(symbol, (None, None))
        end = timeframe.closed_until(self._services.clock.now())
        start = timeframe.open_time(end - period.length)
        self._loading.set_visibility(True)
        problem = None
        candles: list[Candle] = []
        try:
            candles = await run.io_bound(self._services.candles.load, symbol, timeframe, start, end)
        except CandleStorageError as error:
            problem = str(error)
        if chosen != (self._symbol, self._timeframe, self._period):
            return  # se eligió otra cosa mientras cargaba

        self._loading.set_visibility(False)
        self._chart.clear()
        with self._chart:
            if candles:
                self._show_candles(candles, timeframe)
            else:
                name = symbol.removesuffix("USDT")
                ui.label(f"{name} en {timeframe}").classes("text-lg font-semibold")
                if config and config.active:
                    message = f"{describe(config, self._drawn)}. Aquí aparecerán sus velas."
                else:
                    message = f"Aún no hay velas. Activa {name} para descargar su historial."
                ui.label(problem or message).classes("muted")

    def _show_candles(self, candles: list[Candle], timeframe: Timeframe) -> None:
        last = candles[-1]
        with ui.row().classes("w-full items-baseline justify-between gap-x-4 gap-y-1"):
            name = self._symbol.removesuffix("USDT")
            ui.label(f"{name} en {timeframe}").classes("text-lg font-semibold")
            ui.label(f"{last.close.normalize():,f} USDT").classes("text-lg number").mark("price")
        ui.echart(candle_chart(candles, timeframe)).classes("w-full h-[55vh] min-h-80").props(
            f'role="img" aria-label="Velas de {name} en {timeframe}"'
        )
        # Lo que falte al final aún no es un hueco: puede estar por descargarse.
        end = last.open_time + timeframe.duration
        gaps = find_gaps(
            [candle.open_time for candle in candles], timeframe, candles[0].open_time, end
        )
        with ui.column().classes("gap-0 muted text-sm"):
            ui.label(f"{len(candles):,} velas cerradas · {describe_gaps(gaps, timeframe)}")
            ui.label(f"Última: {moment(last.open_time, timeframe)} · horas de Guatemala")
        with ui.expansion(f"Ver las últimas {LAST_ROWS} velas").classes("w-full"):
            _table(candles[: -LAST_ROWS - 1 : -1], timeframe)


def _table(candles: list[Candle], timeframe: Timeframe) -> None:
    columns = {"open": "Apertura", "high": "Máximo", "low": "Mínimo", "close": "Cierre"}
    ui.table(
        columns=[
            {"name": "at", "label": "Vela", "field": "at", "align": "left"},
            *({"name": key, "label": label, "field": key} for key, label in columns.items()),
        ],
        rows=[
            {"at": moment(candle.open_time, timeframe)}
            | {key: f"{getattr(candle, key).normalize():,f}" for key in columns}
            for candle in candles
        ],
        row_key="at",
    ).classes("w-full number").props("flat dense")
