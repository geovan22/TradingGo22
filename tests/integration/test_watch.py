"""Activar criptos, desde la ruta hasta la base de datos."""

import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from atalayacoin import main
from atalayacoin.application.candle_updates import CandleUpdates, UpdateState
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.market.watch import Purpose
from atalayacoin.domain.ports.market_data import MarketDataError
from atalayacoin.domain.trading.settings import OperatingSettings
from atalayacoin.infrastructure.binance.market_data import BinanceMarketData
from atalayacoin.infrastructure.persistence.settings_repository import SqlSettingsRepository
from atalayacoin.infrastructure.persistence.watch_repository import SqlWatchRepository
from tests.fakes import BITCOIN, RECORDED_AT, FakeMarket, FakeSync

THREE = ["BTCUSDT", "ETHUSDT", "DOGEUSDT"]


@pytest.fixture(autouse=True)
def amounts(client: TestClient) -> None:
    client.patch("/settings", json={"capital_limit_usdt": "24", "max_order_usdt": "6"})


def activate(client: TestClient, *symbols: str, **options: str) -> Any:
    response = client.post("/watch-configs", json={"symbols": symbols, **options})
    assert response.status_code == 202, response.text
    return response.json()


def finished(client: TestClient) -> list[dict[str, Any]]:
    """Lo que muestra la ruta cuando ya no queda nada por descargar."""
    for _ in range(200):
        configs: list[dict[str, Any]] = client.get("/watch-configs").json()
        states = {config["candles"]["state"] for config in configs if config["candles"]}
        if not states & {"waiting", "updating"}:
            return configs
        time.sleep(0.01)
    raise AssertionError("la descarga no termina")


def summary(configs: list[dict[str, Any]]) -> list[tuple[str, str, str, bool]]:
    return [(c["symbol"], c["timeframe"], c["purpose"], c["active"]) for c in configs]


def test_three_pairs_and_a_timeframe(client: TestClient, sync: FakeSync) -> None:
    sync.release.clear()
    answer = activate(client, *THREE, timeframe="1h")

    assert summary(answer) == [(name, "1h", "trading", True) for name in THREE]
    assert {config["candles"]["state"] for config in answer} <= {"waiting", "updating"}

    sync.release.set()
    configs = finished(client)
    assert sync.asked == [(name, Timeframe.H1) for name in THREE]
    assert configs[0]["candles"] == {
        "state": "ready",
        "total": 5,
        "first": "2026-12-24T06:11:25Z",
        "last": "2026-12-24T06:11:25Z",
        "gaps": [{"start": "2026-12-24T06:11:25Z", "end": "2026-12-24T07:11:25Z"}],
        "reason": None,
    }


def test_by_default_it_is_to_trade_in_4h(client: TestClient) -> None:
    assert summary(activate(client, " btcusdt ")) == [("BTCUSDT", "4h", "trading", True)]


def test_activating_again_repeats_nothing(client: TestClient, sync: FakeSync) -> None:
    sync.release.clear()
    activate(client, "BTCUSDT", "BTCUSDT")
    activate(client, "ETHUSDT", "BTCUSDT")
    sync.release.set()

    assert [config["symbol"] for config in finished(client)] == ["BTCUSDT", "ETHUSDT"]
    assert sorted(sync.asked) == [("BTCUSDT", "4h"), ("ETHUSDT", "4h")]


def test_each_timeframe_and_purpose_is_separate(client: TestClient) -> None:
    activate(client, "BTCUSDT")
    activate(client, "BTCUSDT", timeframe="1d")
    configs = activate(client, "BTCUSDT", purpose="training")

    client.patch(f"/watch-configs/{configs[0]['id']}", json={"active": False})

    assert summary(finished(client)) == [
        ("BTCUSDT", "4h", "trading", False),
        ("BTCUSDT", "1d", "trading", True),
        ("BTCUSDT", "4h", "training", True),
    ]


def test_to_trade_the_pair_must_be_in_the_list(
    client: TestClient, binance: FakeMarket, sync: FakeSync
) -> None:
    binance.pairs["ADAUSDT"] = BITCOIN | {"symbol": "ADAUSDT"}

    response = client.post("/watch-configs", json={"symbols": ["BTCUSDT", "ADAUSDT"]})

    assert response.status_code == 422
    assert response.json()["detail"].endswith("No está en la lista: ADAUSDT")
    assert client.get("/watch-configs").json() == []
    assert sync.asked == []


def test_a_pair_that_cannot_be_traded_is_not_activated(client: TestClient, sync: FakeSync) -> None:
    client.patch("/settings", json={"capital_limit_usdt": "23.99"})

    response = client.post("/watch-configs", json={"symbols": ["DOGEUSDT", "BTCUSDT"]})

    assert response.status_code == 422
    assert response.json()["detail"] == "BTCUSDT: necesita un capital de 24.00 USDT"
    assert client.get("/watch-configs").json() == []
    assert sync.asked == []


def test_to_train_neither_the_list_nor_the_capital_matter(
    client: TestClient, binance: FakeMarket
) -> None:
    client.patch("/settings", json={"capital_limit_usdt": None})
    binance.pairs["ADAUSDT"] = BITCOIN | {"symbol": "ADAUSDT", "status": "BREAK"}

    configs = activate(client, "ADAUSDT", purpose="training")

    assert summary(configs) == [("ADAUSDT", "4h", "training", True)]


@pytest.mark.parametrize(
    ("symbol", "message"),
    [("NOEXISTE", "Binance no tiene alguno"), ("ETHBTC", "No se compran con USDT: ETHBTC")],
)
def test_pairs_that_do_not_serve_to_train(
    client: TestClient, binance: FakeMarket, symbol: str, message: str
) -> None:
    binance.pairs["ETHBTC"] = BITCOIN | {"symbol": "ETHBTC", "quoteAsset": "BTC"}

    response = client.post("/watch-configs", json={"symbols": [symbol], "purpose": "training"})

    assert response.status_code == 422
    assert message in response.json()["detail"]
    assert client.get("/watch-configs").json() == []


def test_deactivate_and_activate_again(client: TestClient, sync: FakeSync) -> None:
    path = f"/watch-configs/{activate(client, 'BTCUSDT')[0]['id']}"
    finished(client)

    assert summary(client.patch(path, json={"active": False}).json())[0][3] is False
    assert len(sync.asked) == 1

    assert summary(client.patch(path, json={"active": True}).json())[0][3] is True
    finished(client)
    assert len(sync.asked) == 2

    client.patch(path, json={"active": False})
    client.patch("/settings", json={"capital_limit_usdt": "10"})
    assert client.patch(path, json={"active": True}).status_code == 422
    assert summary(finished(client))[0][3] is False


def test_an_unknown_configuration(client: TestClient) -> None:
    assert client.patch("/watch-configs/99", json={"active": False}).status_code == 404


def test_a_failed_download_is_shown_and_can_be_retried(client: TestClient, sync: FakeSync) -> None:
    sync.error = MarketDataError("sin conexión")
    activate(client, "BTCUSDT", "ETHUSDT")

    failed = finished(client)
    assert [config["candles"]["state"] for config in failed] == ["failed", "failed"]
    assert failed[0]["candles"]["reason"] == "sin conexión"
    assert failed[0]["active"]

    sync.error = None
    activate(client, "BTCUSDT")
    assert [config["candles"]["state"] for config in finished(client)] == ["ready", "failed"]


def test_without_binance_nothing_is_activated(client: TestClient, binance: FakeMarket) -> None:
    binance.answer = lambda _: binance.reply({}, 503)

    assert client.post("/watch-configs", json={"symbols": ["BTCUSDT"]}).status_code == 503
    assert client.get("/watch-configs").json() == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"symbols": []},
        {"symbols": [""]},
        {"symbols": "BTCUSDT"},
        {"symbols": ["BTCUSDT"] * 51},
        {"symbols": ["BTCUSDT"], "timeframe": "5m"},
        {"symbols": ["BTCUSDT"], "purpose": "futures"},
        {"symbols": ["BTCUSDT"], "temporalidad": "4h"},
    ],
)
def test_invalid_requests(client: TestClient, body: dict[str, Any]) -> None:
    assert client.post("/watch-configs", json=body).status_code == 422


def test_at_startup_only_the_active_ones_are_updated(
    client: TestClient, engine: Engine, market: BinanceMarketData, sync: FakeSync
) -> None:
    first = activate(client, "BTCUSDT", "ETHUSDT")[0]
    client.patch(f"/watch-configs/{first['id']}", json={"active": False})
    finished(client)
    sync.asked.clear()
    updates = CandleUpdates(sync)

    main.build_watch_list(engine, market, updates).update_candles()

    while (update := updates.get("ETHUSDT", Timeframe.H4)) is None or not update.report:
        time.sleep(0.01)
    updates.close()
    assert sync.asked == [("ETHUSDT", Timeframe.H4)]
    assert updates.get("BTCUSDT", Timeframe.H4) is None


def test_closing_ends_the_current_one_and_forgets_the_rest(sync: FakeSync) -> None:
    sync.release.clear()
    updates = CandleUpdates(sync)
    updates.request("BTCUSDT", Timeframe.H4)
    updates.request("ETHUSDT", Timeframe.H4)
    while not sync.asked:
        time.sleep(0.01)

    with ThreadPoolExecutor() as pool:
        closing = pool.submit(updates.close)
        time.sleep(0.05)
        sync.release.set()
        closing.result(timeout=10)

    assert sync.asked == [("BTCUSDT", Timeframe.H4)]
    update = updates.get("BTCUSDT", Timeframe.H4)
    assert update is not None
    assert update.state is UpdateState.READY


def test_simultaneous_changes_wait_their_turn(client: TestClient, engine: Engine) -> None:
    client.get("/symbols")  # guarda los pares
    repository = SqlWatchRepository(engine)
    waiting: list[Future[None]] = []

    def change(current: OperatingSettings) -> OperatingSettings:
        waiting.append(pool.submit(repository.activate, ["BTCUSDT"], Timeframe.H4, Purpose.TRADING))
        with pytest.raises(TimeoutError):
            waiting[0].result(timeout=0.3)
        return replace(current, max_order_usdt=Decimal(7))

    with ThreadPoolExecutor() as pool:
        SqlSettingsRepository(engine).update(change, RECORDED_AT)
        waiting[0].result(timeout=10)

    assert [config.symbol for config in repository.load()] == ["BTCUSDT"]
