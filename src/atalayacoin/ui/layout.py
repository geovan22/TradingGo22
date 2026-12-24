"""Lo común a todas las pantallas: colores, encabezado con el modo y navegación inferior."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from nicegui import ui

from atalayacoin.domain.trading.mode import TradingMode

BACKGROUND = "#0f1317"
SURFACE = "#171d23"
LINE = "#2a343e"
TEXT = "#e6e9ec"
MUTED = "#93a0ab"
ACCENT = "#f2a93b"
DANGER = "#e34948"


@dataclass(frozen=True, slots=True)
class Screen:
    path: str
    name: str
    icon: str


ANALYSIS = Screen("/analisis", "Análisis", "candlestick_chart")
SETTINGS = Screen("/ajustes", "Ajustes", "tune")
SCREENS = (ANALYSIS, SETTINGS)

_STYLE = f"""
body {{ background: {BACKGROUND}; color: {TEXT}; }}
.nicegui-content {{ padding: 0; }}
.panel {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 12px; }}
.muted {{ color: {MUTED}; }}
.number {{ font-variant-numeric: tabular-nums; }}
.bar {{ background: {SURFACE}; border-color: {LINE}; }}
.q-btn-group {{ background: {BACKGROUND}; box-shadow: none; border: 1px solid {LINE}; }}
.q-notifications__list--bottom {{ margin-bottom: 64px; }}
:focus-visible {{ outline: 2px solid {ACCENT}; outline-offset: 2px; }}
"""


@contextmanager
def frame(current: Screen, mode: TradingMode) -> Iterator[None]:
    """Marco de una pantalla. Su contenido va dentro del `with`."""
    ui.page_title(f"{current.name} · AtalayaCoin")
    ui.colors(primary=ACCENT, negative=DANGER, dark=SURFACE, dark_page=BACKGROUND, ink=BACKGROUND)
    ui.add_css(_STYLE)

    real = mode is TradingMode.LIVE
    with ui.header().classes("bar border-b p-0 gap-0 flex-col items-stretch"):
        if real:
            ui.label("REAL · Operas con dinero real").classes(
                "w-full text-center text-white font-bold py-1"
            ).style(f"background: {DANGER}")
        with ui.row().classes("w-full max-w-5xl mx-auto px-4 py-2 items-center justify-between"):
            ui.label("AtalayaCoin").classes("text-lg font-semibold")
            if not real:
                ui.label("DEMO · dinero ficticio").classes(
                    "muted text-sm border rounded-full px-3 py-0.5"
                ).style(f"border-color: {LINE}")

    with ui.column().classes("w-full max-w-5xl mx-auto p-4 gap-4"):
        yield

    with (
        ui.footer().classes("bar border-t p-0"),
        ui.element("nav").classes("w-full max-w-5xl mx-auto flex").props('aria-label="Pantallas"'),
    ):
        for screen in SCREENS:
            active = screen is current
            link = ui.link(target=screen.path).classes(
                "flex-1 flex flex-col items-center py-2 no-underline"
            )
            link.style(f"color: {ACCENT if active else MUTED}")
            if active:
                link.props('aria-current="page"')
            with link:
                ui.icon(screen.icon, size="24px")
                ui.label(screen.name).classes("text-xs")


def show_error(message: str) -> None:
    close = {"label": "Cerrar", "color": "white"}
    ui.notify(message, type="negative", multi_line=True, timeout=8000, actions=[close])
