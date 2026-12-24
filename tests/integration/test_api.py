import logging
from collections.abc import Collection, Iterator

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from starlette.websockets import WebSocketDisconnect

from atalayacoin.api.app import create_app
from atalayacoin.application.candle_updates import CandleUpdates
from atalayacoin.application.health import Probe
from atalayacoin.application.symbols import SymbolCatalog
from atalayacoin.application.watch import WatchList
from atalayacoin.domain.ports.clock import Clock
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData
from atalayacoin.infrastructure.clock import SystemClock
from atalayacoin.infrastructure.persistence.settings_repository import SqlSettingsRepository
from atalayacoin.infrastructure.persistence.symbol_repository import SqlSymbolRepository
from atalayacoin.infrastructure.persistence.watch_repository import SqlWatchRepository
from tests.conftest import API_TOKEN
from tests.fakes import FakeSync

AUTH = {"Authorization": f"Bearer {API_TOKEN}"}


def build(
    *,
    token: str = API_TOKEN,
    probe: Probe = lambda: None,
    clock: Clock | None = None,
    screens: Collection[str] = (),
) -> FastAPI:
    # Estas pruebas no usan la base de datos ni Binance.
    engine, clock = create_engine("sqlite://"), clock or SystemClock()
    repository = SqlSettingsRepository(engine)
    catalog = SymbolCatalog(
        BinanceMarketData(clock), SqlSymbolRepository(engine), repository, clock
    )
    return create_app(
        api_token=token,
        probes={"database": probe},
        settings_repository=repository,
        catalog=catalog,
        watch_list=WatchList(catalog, SqlWatchRepository(engine), CandleUpdates(FakeSync())),
        clock=clock,
        screens=screens,
    )


def fail() -> None:
    raise ConnectionError("sin conexión")


@pytest.fixture
def app() -> FastAPI:
    return build()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "components": {"database": "ok"}}


def test_health_reports_a_failure_without_details() -> None:
    app = build(probe=fail)

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "components": {"database": "error"}}


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": ""},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer otro"},
        {"Authorization": API_TOKEN},
        {"Authorization": f"Basic {API_TOKEN}"},
        {"Authorization": f"Bearer {API_TOKEN}x"},
        {"Authorization": b"Bearer \xf1"},
    ],
)
@pytest.mark.parametrize(
    "path",
    [
        "/openapi.json",
        "/settings",
        "/symbols",
        "/watch-configs",
        "/no-existe",
        "/health/",
        "/health/x",
        "//health",
    ],
)
def test_everything_else_needs_the_token(
    client: TestClient, path: str, headers: dict[str, str]
) -> None:
    response = client.get(f"http://testserver{path}", headers=headers, follow_redirects=False)

    assert response.status_code == 401


def test_token_with_accents_works() -> None:
    token = "contraseña-larga-de-mi-atalaya-para-operar"
    app = build(token=token)

    with TestClient(app) as client:
        response = client.get(
            "/openapi.json", headers={b"Authorization": f"Bearer {token}".encode()}
        )

    assert response.status_code == 200


def test_a_new_route_is_protected_from_the_start(app: FastAPI, client: TestClient) -> None:
    app.add_api_route("/nueva", lambda: "datos", methods=["GET"])

    assert client.get("/nueva").status_code == 401
    assert client.get("/nueva", headers=AUTH).json() == "datos"


def test_websockets_need_the_token(app: FastAPI, client: TestClient) -> None:
    async def echo(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_text("datos")
        await websocket.close()

    app.add_api_websocket_route("/ws", echo)

    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws"):
        pass
    with client.websocket_connect("/ws", headers=AUTH) as websocket:
        assert websocket.receive_text() == "datos"


def test_requests_are_logged_without_parameters(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="atalayacoin"):
        client.get("/health")
        client.get("/openapi.json?clave=visible", headers=AUTH)

    records = [r.__dict__ for r in caplog.records if r.name.startswith("atalayacoin")]
    assert [(r["path"], r["status"]) for r in records] == [("/openapi.json", 200)]
    assert "visible" not in str(records)


def test_unexpected_errors_are_logged_as_500(
    app: FastAPI, client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    app.add_api_route("/falla", fail, methods=["GET"])

    with caplog.at_level(logging.INFO, logger="atalayacoin"):
        response = client.get("/falla", headers=AUTH)

    assert response.status_code == 500
    assert "sin conexión" not in response.text
    assert caplog.records[-1].__dict__["status"] == 500
