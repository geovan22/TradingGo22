"""Acceso con token y registro de cada petición."""

import logging
import secrets
from collections.abc import Collection
from time import perf_counter

from starlette.datastructures import Headers
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from starlette.websockets import WebSocketClose

from atalayacoin.api.login import COOKIE, LOGIN_PATH, Sessions

SCREEN_FILES = "/_nicegui"  # archivos y conexión en vivo de las pantallas

logger = logging.getLogger(__name__)


class RequireToken:
    """Rechaza todo lo que no esté en `public_paths` si no trae el token.

    Las pantallas admiten además la sesión del navegador. Es un middleware y no una dependencia de
    cada ruta para que una ruta nueva nazca protegida.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        token: str,
        public_paths: Collection[str],
        screens: Collection[str],
        sessions: Sessions,
    ) -> None:
        self._app = app
        self._token = token.encode()
        self._public_paths = frozenset(public_paths)
        self._screens = frozenset(screens)
        self._sessions = sessions

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "lifespan"
            or scope["path"] in self._public_paths
            or self._has_token(scope)
            or self._has_session(scope)
        ):
            await self._app(scope, receive, send)
        elif scope["type"] == "websocket":
            await WebSocketClose(code=1008)(scope, receive, send)
        else:
            response: Response = JSONResponse(
                {"detail": "Falta el token de acceso o no es válido"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            if scope["path"] in self._screens:
                response = RedirectResponse(LOGIN_PATH, status_code=303)
            await response(scope, receive, send)

    def _has_token(self, scope: Scope) -> bool:
        scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
        # Starlette lee las cabeceras como latin-1; así se recuperan los bytes originales.
        sent = token.encode("latin-1")
        return scheme.lower() == "bearer" and secrets.compare_digest(sent, self._token)

    def _has_session(self, scope: Scope) -> bool:
        path: str = scope["path"]
        if path not in self._screens and not path.startswith(SCREEN_FILES):
            return False
        return self._sessions.is_valid(HTTPConnection(scope).cookies.get(COOKIE, ""))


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
            quiet = scope["path"] in self._quiet_paths or scope["path"].startswith(SCREEN_FILES)
            if status >= 400 or not quiet:
                logger.info(
                    "Petición",
                    extra={
                        "method": scope["method"],
                        "path": scope["path"],
                        "status": status,
                        "duration_ms": round((perf_counter() - start) * 1000, 1),
                    },
                )
