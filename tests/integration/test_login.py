"""Entrar desde el navegador."""

from collections.abc import Iterator

import pytest
from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from atalayacoin.api.login import COOKIE, LASTS
from tests.conftest import API_TOKEN
from tests.fakes import MovableClock
from tests.integration.test_api import build


@pytest.fixture
def clock() -> MovableClock:
    return MovableClock()


@pytest.fixture
def browser(clock: MovableClock) -> Iterator[TestClient]:
    app = build(clock=clock, screens={"/", "/analisis"})
    for path in ("/", "/analisis", "/otra", "/_nicegui/archivo.js"):
        app.add_api_route(path, lambda: "contenido", methods=["GET"])

    async def live(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.close()

    app.add_api_websocket_route("/_nicegui_ws/socket.io", live)
    with TestClient(app, follow_redirects=False) as client:
        yield client


def enter(browser: TestClient, token: str = API_TOKEN) -> int:
    return browser.post("/login", data={"token": token}).status_code


def test_without_a_session_screens_lead_to_the_login(browser: TestClient) -> None:
    response = browser.get("/analisis")

    assert (response.status_code, response.headers["location"]) == (303, "/login")
    assert browser.get("/_nicegui/archivo.js").status_code == 401
    with pytest.raises(WebSocketDisconnect), browser.websocket_connect("/_nicegui_ws/socket.io"):
        pass
    assert "Token de acceso" in browser.get("/login").text


def test_the_token_opens_the_screens_but_not_the_api(browser: TestClient) -> None:
    response = browser.post("/login", data={"token": f" {API_TOKEN} "})

    assert (response.status_code, response.headers["location"]) == (303, "/")
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert API_TOKEN not in cookie

    assert browser.get("/analisis").status_code == 200
    assert browser.get("/_nicegui/archivo.js").status_code == 200
    with browser.websocket_connect("/_nicegui_ws/socket.io"):
        pass
    # Una ruta que no está en la lista de pantallas pide el token, también con la sesión abierta.
    for path in ("/settings", "/watch-configs", "/otra", "/openapi.json"):
        assert browser.get(path).status_code == 401


@pytest.mark.parametrize("token", ["", "otro", API_TOKEN[:-1], "contraseña", "\x00"])
def test_a_wrong_token_does_not_enter(browser: TestClient, token: str) -> None:
    assert enter(browser, token) == 401
    assert COOKIE not in browser.cookies
    assert browser.get("/analisis").status_code == 303


def test_the_session_ends(browser: TestClient, clock: MovableClock) -> None:
    enter(browser)
    clock.time += LASTS
    assert browser.get("/analisis").status_code == 303


def test_leaving_closes_the_session(browser: TestClient) -> None:
    enter(browser)
    assert browser.post("/logout").headers["location"] == "/login"
    assert browser.get("/analisis").status_code == 303


def test_a_forged_cookie_does_not_enter(browser: TestClient, clock: MovableClock) -> None:
    enter(browser)
    expires, _, signature = browser.cookies[COOKIE].partition(".")
    other = TestClient(build(token="x" * 32, clock=clock, screens={"/analisis"}))
    other.post("/login", data={"token": "x" * 32}, follow_redirects=False)

    for forged in (
        "",
        ".",
        "abc",
        f"{int(expires) + 1}.{signature}",
        f"{expires}.",
        f"{expires}.{signature[:-1]}",
        f"{expires}.ñ",
        other.cookies[COOKIE],
    ):
        browser.cookies.clear()
        cookie = f"{COOKIE}={forged}".encode()
        assert browser.get("/analisis", headers={b"cookie": cookie}).status_code == 303
