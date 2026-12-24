"""Entrada desde el navegador, que no puede enviar la cabecera con el token.

Se escribe el token una vez y queda una cookie firmada. La cookie solo sirve para las pantallas:
la API sigue pidiendo el token en cada petición.
"""

import hmac
import secrets
from datetime import timedelta
from urllib.parse import parse_qs

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse

from atalayacoin.domain.ports.clock import Clock

LOGIN_PATH = "/login"
LOGOUT_PATH = "/logout"
COOKIE = "atalayacoin_session"
LASTS = timedelta(days=30)

_PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AtalayaCoin</title>
<link rel="icon" href="data:,">
<style>
  body { margin: 0; min-height: 100vh; display: grid; place-items: center;
         background: #0f1317; color: #e6e9ec; font: 16px/1.5 system-ui, sans-serif; }
  form { width: min(20rem, calc(100vw - 3rem)); display: grid; gap: .75rem; }
  h1 { margin: 0; font-size: 1.5rem; }
  p { margin: 0; color: #93a0ab; }
  .error { color: #ff8f8a; }
  input, button { font: inherit; padding: .7rem .9rem; border-radius: .5rem; }
  input { border: 1px solid #3a4653; background: #171d23; color: inherit; }
  button { border: 0; background: #f2a93b; color: #0f1317; font-weight: 600; cursor: pointer; }
  :focus-visible { outline: 2px solid #f2a93b; outline-offset: 2px; }
</style>
</head>
<body>
<form method="post" action="/login">
  <h1>AtalayaCoin</h1>
  <!--message-->
  <input name="username" value="atalayacoin" autocomplete="username" hidden>
  <label for="token">Token de acceso</label>
  <input id="token" name="token" type="password" autocomplete="current-password" required autofocus>
  <button>Entrar</button>
</form>
</body>
</html>
"""
_HINT = "<p>Es el API_TOKEN de tu archivo .env.</p>"
_WRONG = '<p class="error" role="alert">Ese token no es correcto. Es el API_TOKEN de tu .env.</p>'


class Sessions:
    """Cookies firmadas con el token: si el token cambia, dejan de servir."""

    def __init__(self, token: str, clock: Clock) -> None:
        self._key = hmac.digest(token.encode(), b"atalayacoin-session", "sha256")
        self._clock = clock

    def issue(self) -> str:
        expires = str(int((self._clock.now() + LASTS).timestamp()))
        return f"{expires}.{self._sign(expires)}"

    def is_valid(self, cookie: str) -> bool:
        expires, _, signature = cookie.partition(".")
        return (
            secrets.compare_digest(signature.encode(), self._sign(expires).encode())
            and self._clock.now().timestamp() < int(expires)  # firmado: es un número
        )

    def _sign(self, expires: str) -> str:
        return hmac.new(self._key, expires.encode(), "sha256").hexdigest()


def login_router(token: str, sessions: Sessions) -> APIRouter:
    router = APIRouter(include_in_schema=False)

    @router.get(LOGIN_PATH)
    def page() -> HTMLResponse:
        return HTMLResponse(_PAGE.replace("<!--message-->", _HINT))

    @router.post(LOGIN_PATH)
    async def enter(request: Request) -> Response:
        form = parse_qs((await request.body()).decode(errors="replace"))
        sent = form.get("token", [""])[0].strip()
        if not secrets.compare_digest(sent.encode(errors="replace"), token.encode()):
            page = _PAGE.replace("<!--message-->", _WRONG)
            return HTMLResponse(page, status.HTTP_401_UNAUTHORIZED)
        response = RedirectResponse("/", status.HTTP_303_SEE_OTHER)
        # `strict`: ninguna otra página puede usar la sesión, ni por WebSocket.
        response.set_cookie(
            COOKIE,
            sessions.issue(),
            max_age=int(LASTS.total_seconds()),
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
        )
        return response

    @router.post(LOGOUT_PATH)
    def leave() -> RedirectResponse:
        response = RedirectResponse(LOGIN_PATH, status.HTTP_303_SEE_OTHER)
        response.delete_cookie(COOKIE)
        return response

    return router
