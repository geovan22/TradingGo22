"""Ruta /watch-configs: activar o desactivar criptos y ver cómo va su historial."""

from datetime import datetime
from typing import Annotated, Self

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

from atalayacoin.application.candle_updates import CandleUpdate, UpdateState
from atalayacoin.application.watch import WatchList
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.market.watch import Purpose, WatchConfig

SymbolName = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=32)
]


class WatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[SymbolName] = Field(min_length=1, max_length=50)
    timeframe: Timeframe = Timeframe.H4
    purpose: Purpose = Purpose.TRADING


class WatchChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: StrictBool


class GapResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    start: datetime
    end: datetime


class CandlesResponse(BaseModel):
    state: UpdateState
    total: int | None = None
    first: datetime | None = None
    last: datetime | None = None
    gaps: list[GapResponse] = []
    reason: str | None = None

    @classmethod
    def of(cls, update: CandleUpdate) -> Self:
        if update.report is None:
            return cls(state=update.state, reason=update.reason)
        return cls(
            state=update.state,
            total=update.report.total,
            first=update.report.first,
            last=update.report.last,
            gaps=[GapResponse.model_validate(gap) for gap in update.report.gaps],
        )


class WatchResponse(BaseModel):
    id: int
    symbol: str
    timeframe: Timeframe
    purpose: Purpose
    active: bool
    candles: CandlesResponse | None
    """Vacío si no se han pedido desde que arrancó la app."""

    @classmethod
    def of(cls, config: WatchConfig, update: CandleUpdate | None) -> Self:
        return cls(
            id=config.id,
            symbol=config.symbol,
            timeframe=config.timeframe,
            purpose=config.purpose,
            active=config.active,
            candles=CandlesResponse.of(update) if update else None,
        )


def watch_router(watch_list: WatchList) -> APIRouter:
    router = APIRouter(prefix="/watch-configs")

    @router.get("")
    def read() -> list[WatchResponse]:
        return [WatchResponse.of(config, update) for config, update in watch_list.load()]

    # 202: las criptos quedan activas, y su historial se descarga después de responder.
    @router.post("", status_code=status.HTTP_202_ACCEPTED)
    def activate(body: WatchRequest) -> list[WatchResponse]:
        watch_list.activate(body.symbols, body.timeframe, body.purpose)
        return read()

    @router.patch("/{config_id}")
    def change(config_id: int, body: WatchChange) -> list[WatchResponse]:
        if not watch_list.set_active(config_id, body.active):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe esa configuración")
        return read()

    return router
