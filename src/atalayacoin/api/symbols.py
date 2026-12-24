"""Ruta /symbols: criptos disponibles y qué hace falta para operar cada una."""

from decimal import Decimal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from atalayacoin.application.symbols import SymbolCatalog, SymbolStatus


class SymbolResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    trading: bool
    daily_volume_usdt: Decimal
    min_order_usdt: Decimal
    capital_needed_usdt: Decimal
    problems: list[str]


def symbols_router(catalog: SymbolCatalog) -> APIRouter:
    router = APIRouter(prefix="/symbols")

    @router.get("", response_model=list[SymbolResponse])
    def read() -> list[SymbolStatus]:
        return catalog.available()

    return router
