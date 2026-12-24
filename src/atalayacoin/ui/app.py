"""Agrega las pantallas a la app de FastAPI."""

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from nicegui import ui

from atalayacoin.ui.analysis import AnalysisScreen
from atalayacoin.ui.layout import ANALYSIS, SCREENS, SETTINGS, frame
from atalayacoin.ui.services import Services
from atalayacoin.ui.settings import build_settings

HOME = "/"
PATHS = frozenset({HOME, *(screen.path for screen in SCREENS)})


def add_pages(services: Services) -> None:
    @ui.page(HOME)
    def home() -> RedirectResponse:
        return RedirectResponse(ANALYSIS.path)

    @ui.page(ANALYSIS.path)
    async def analysis() -> None:
        with frame(ANALYSIS, services.mode):
            await AnalysisScreen(services).build()

    @ui.page(SETTINGS.path)
    async def settings() -> None:
        with frame(SETTINGS, services.mode):
            await build_settings(services)


def add_ui(app: FastAPI, services: Services) -> None:
    add_pages(services)
    ui.run_with(
        app, title="AtalayaCoin", favicon="🗼", dark=True, language="es", show_welcome_message=False
    )
