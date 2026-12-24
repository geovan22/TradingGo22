"""Ruta /settings: ver y cambiar la configuración de operación."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, BeforeValidator, ConfigDict, StrictInt

from atalayacoin.application.settings import update_settings
from atalayacoin.domain.ports.clock import Clock
from atalayacoin.domain.ports.settings_repository import SettingsRepository
from atalayacoin.domain.trading.mode import Autonomy
from atalayacoin.domain.trading.settings import OperatingSettings


def _no_float(value: object) -> object:
    if isinstance(value, float):
        raise ValueError('los decimales se envían entre comillas, por ejemplo "0.01"')
    return value


ExactNumber = Annotated[Decimal, BeforeValidator(_no_float)]


class SettingsUpdate(BaseModel):
    """Solo se cambia lo que se envía. Un nombre mal escrito se rechaza."""

    model_config = ConfigDict(extra="forbid")

    autonomy: Autonomy = Autonomy.MANUAL
    shadow_enabled: bool = True
    capital_limit_usdt: ExactNumber | None = None
    max_order_usdt: ExactNumber | None = None
    risk_per_trade: ExactNumber = Decimal(0)
    telegram_chat_id: StrictInt | None = None


class SettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    autonomy: Autonomy
    shadow_enabled: bool
    capital_limit_usdt: Decimal | None
    max_order_usdt: Decimal | None
    risk_per_trade: Decimal
    telegram_chat_id: int | None
    missing_to_trade: list[str]


def settings_router(repository: SettingsRepository, clock: Clock) -> APIRouter:
    router = APIRouter(prefix="/settings")

    @router.get("", response_model=SettingsResponse)
    def read() -> OperatingSettings:
        return repository.load()

    @router.patch("", response_model=SettingsResponse)
    def update(body: SettingsUpdate) -> OperatingSettings:
        return update_settings(repository, clock, body.model_dump(exclude_unset=True))

    return router
