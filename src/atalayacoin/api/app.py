"""App de FastAPI. Recibe sus dependencias ya construidas."""

import json
import logging
from collections.abc import Collection, Mapping
from typing import Literal

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from atalayacoin.api.login import LOGIN_PATH, LOGOUT_PATH, Sessions, login_router
from atalayacoin.api.middleware import LogRequests, RequireToken
from atalayacoin.api.settings import settings_router
from atalayacoin.api.symbols import symbols_router
from atalayacoin.api.watch import watch_router
from atalayacoin.application.health import Probe, check_health
from atalayacoin.application.symbols import SymbolCatalog
from atalayacoin.application.watch import WatchList
from atalayacoin.domain.market.watch import InvalidWatchError
from atalayacoin.domain.ports.clock import Clock
from atalayacoin.domain.ports.market_data import MarketDataError
from atalayacoin.domain.ports.settings_repository import SettingsRepository
from atalayacoin.domain.trading.settings import InvalidSettingsError

HEALTH_PATH = "/health"

logger = logging.getLogger(__name__)


class HealthResponse(BaseModel):
    status: Literal["ok", "error"]
    components: dict[str, Literal["ok", "error"]]


def create_app(
    *,
    api_token: str,
    probes: Mapping[str, Probe],
    settings_repository: SettingsRepository,
    catalog: SymbolCatalog,
    watch_list: WatchList,
    clock: Clock,
    screens: Collection[str] = (),
) -> FastAPI:
    """`screens` son las páginas a las que se entra con la sesión del navegador."""
    # Las páginas /docs y /redoc no pueden enviar el token; queda /openapi.json, protegido.
    app = FastAPI(title="AtalayaCoin", docs_url=None, redoc_url=None)

    # El último en agregarse es el primero en ejecutarse.
    sessions = Sessions(api_token, clock)
    app.add_middleware(
        RequireToken,
        token=api_token,
        public_paths={HEALTH_PATH, LOGIN_PATH, LOGOUT_PATH},
        screens=screens,
        sessions=sessions,
    )
    app.add_middleware(LogRequests, quiet_paths={HEALTH_PATH})

    @app.exception_handler(InvalidSettingsError)
    @app.exception_handler(InvalidWatchError)
    def not_allowed(_request: Request, error: ValueError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status.HTTP_422_UNPROCESSABLE_CONTENT)

    @app.exception_handler(MarketDataError)
    def no_market_data(_request: Request, error: MarketDataError) -> JSONResponse:
        logger.error("Sin datos de Binance", extra={"reason": str(error)})
        return JSONResponse({"detail": str(error)}, status.HTTP_503_SERVICE_UNAVAILABLE)

    @app.exception_handler(RequestValidationError)
    def invalid_request(_request: Request, error: RequestValidationError) -> Response:
        # Sin repetir lo recibido: hay valores que no caben en un JSON, como NaN.
        detail = [
            {key: problem[key] for key in ("type", "loc", "msg")} for problem in error.errors()
        ]
        return Response(
            json.dumps({"detail": detail}),
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            media_type="application/json",
        )

    @app.get(HEALTH_PATH, responses={status.HTTP_503_SERVICE_UNAVAILABLE: {}})
    def health(response: Response) -> HealthResponse:
        report = check_health(probes)
        if not report.healthy:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(
            status="ok" if report.healthy else "error",
            components={name: "ok" if ok else "error" for name, ok in report.components.items()},
        )

    app.include_router(login_router(api_token, sessions))
    app.include_router(settings_router(settings_repository, clock))
    app.include_router(symbols_router(catalog))
    app.include_router(watch_router(watch_list))
    return app
