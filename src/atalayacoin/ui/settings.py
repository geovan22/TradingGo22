"""Pantalla de Ajustes: capital, valor máximo por orden, riesgo y autonomía."""

from decimal import Decimal, InvalidOperation

from nicegui import run, ui

from atalayacoin.application.settings import update_settings
from atalayacoin.domain.trading.mode import Autonomy
from atalayacoin.domain.trading.settings import (
    MAX_RISK_PER_TRADE,
    InvalidSettingsError,
    OperatingSettings,
)
from atalayacoin.ui.layout import show_error
from atalayacoin.ui.services import Services

AUTONOMY = {
    Autonomy.MANUAL: "Manual: solo avisa",
    Autonomy.SEMI: "Semiautomático: pide tu aprobación",
    Autonomy.AUTO: "Automático: opera sin preguntar",
}


def to_decimal(text: str, name: str) -> Decimal | None:
    """Lo escrito en un campo. Vacío es que no hay valor."""
    text = text.strip()
    if not text:
        return None
    if "," in text:  # 1,500 y 1,5 se confunden: mejor no adivinar
        raise InvalidSettingsError(f"{name}: usa punto para los decimales y no separes los miles")
    try:
        return Decimal(text)
    except InvalidOperation:
        raise InvalidSettingsError(f"{name}: {text!r} no es un número") from None


def to_text(value: Decimal | None) -> str:
    return "" if value is None else f"{value.normalize():f}"


async def build_settings(services: Services) -> None:
    current = await run.io_bound(services.settings.load)

    async def save() -> None:
        try:
            percent = to_decimal(risk.value, "Riesgo por operación")
            if percent is None:
                raise InvalidSettingsError("Falta el riesgo por operación")
            values = {
                "capital_limit_usdt": to_decimal(capital.value, "Capital"),
                "max_order_usdt": to_decimal(max_order.value, "Valor máximo por orden"),
                "risk_per_trade": percent / 100,
                "autonomy": autonomy.value,
            }
            saved = await run.io_bound(update_settings, services.settings, services.clock, values)
        except InvalidSettingsError as error:
            show_error(str(error))
            return
        show_missing(saved)
        ui.notify("Ajustes guardados", type="positive")

    def show_missing(settings: OperatingSettings) -> None:
        missing.set_visibility(bool(settings.missing_to_trade))

    ui.label("Ajustes").classes("text-2xl font-semibold")
    with ui.column().classes("panel w-full max-w-xl p-4 gap-4"):
        missing = ui.label(
            "Faltan el capital o el valor máximo por orden. Sin ellos no se puede operar."
        ).mark("missing")
        show_missing(current)
        capital = _amount("Capital (USDT)", current.capital_limit_usdt).mark("capital")
        max_order = _amount("Valor máximo por orden (USDT)", current.max_order_usdt).mark(
            "max-order"
        )
        risk = _amount(
            f"Riesgo por operación (%), máximo {to_text(MAX_RISK_PER_TRADE * 100)}",
            current.risk_per_trade * 100,
        ).mark("risk")
        with ui.column().classes("gap-0"):
            ui.label("Autonomía").classes("muted text-sm")
            autonomy = ui.radio(AUTONOMY, value=current.autonomy).mark("autonomy")
        ui.button("Guardar", on_click=save).props("no-caps unelevated text-color=ink")

    with ui.element("form").props(f'method="post" action="{services.logout_path}"'):
        ui.button("Cerrar sesión", color=None).props("no-caps flat type=submit").classes("muted")


def _amount(label: str, value: Decimal | None) -> ui.input:
    # Texto y no `ui.number`, que pasaría el valor por float.
    return (
        ui.input(label, value=to_text(value))
        .props('outlined inputmode="decimal"')
        .classes("w-full number")
    )
