"""Acceso con token y registro de cada petición."""

import logging
import secrets
from collections.abc import Collection
from time import perf_counter

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from starlette.websockets import WebSocketClose

logger = logging.getLogger(__name__)


class RequireToken:
    """Rechaza todo lo que no esté en `public_paths` si no trae el token.

    Es un middleware y no una dependencia de cada ruta para que una ruta nueva nazca protegida.
    """

    def __init__(self, app: ASGIApp, *, token: str, public_paths: Collection[str]) -> None:
        self._app = app
        self._token = token.encode()
        self._public_paths = frozenset(public_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "lifespan"
            or scope["path"] in self._public_paths
            or self._has_token(scope)
        ):
            await self._app(scope, receive, send)
        elif scope["type"] == "websocket":
            await WebSocketClose(code=1008)(scope, receive, send)
        else:
            response = JSONResponse(
                {"detail": "Falta el token de acceso o no es válido"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)

    def _has_token(self, scope: Scope) -> bool:
        scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
        # Starlette lee las cabeceras como latin-1; así se recuperan los bytes originales.
        sent = token.encode("latin-1")
        return scheme.lower() == "bearer" and secrets.compare_digest(sent, self._token)


class LogRequests:
    """Registra método, ruta, estado y duración. Nunca parámetros ni cabeceras."""

    def __init__(self, app: ASGIApp, *, quiet_paths: Collection[str]) -> None:
        self._app = app
        self._quiet_paths = frozenset(quiet_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        status = 500  # si la app falla antes de responder

        async def watch_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        start = perf_counter()
        try:
            await self._app(scope, receive, watch_status)
        finally:
            if status >= 400 or scope["path"] not in self._quiet_paths:
                logger.info(
                    "Petición",
                    extra={
                        "method": scope["method"],
                        "path": scope["path"],
                        "status": status,
                        "duration_ms": round((perf_counter() - start) * 1000, 1),
                    },
                )
