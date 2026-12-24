"""Dobles que usan varias pruebas."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path
from threading import Event
from typing import Any

import httpx2

from atalayacoin.application.candles import CandleSync, SyncReport
from atalayacoin.application.symbols import OPERATING_SYMBOLS
from atalayacoin.domain.market.gaps import Gap
from atalayacoin.domain.market.timeframe import Timeframe

FIXTURES = Path(__file__).parent / "fixtures" / "binance"
RECORDED_AT = datetime(2026, 12, 24, 6, 11, 25, tzinfo=UTC)
BITCOIN, DOGE = json.loads((FIXTURES / "exchange_info.json").read_text())["symbols"]
TICKERS = json.loads((FIXTURES / "ticker_24hr_mini.json").read_text())


class MovableClock:
    def __init__(self) -> None:
        self.time = RECORDED_AT

    def now(self) -> datetime:
        return self.time


class FakeBinance:
    """Responde lo que se le indique y recuerda lo que le pidieron."""

    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.time = RECORDED_AT
        self.answer: Callable[[httpx2.Request], httpx2.Response] = lambda _: self.reply({})

    def reply(self, body: Any, status: int = 200, **headers: str) -> httpx2.Response:
        date = format_datetime(self.time, usegmt=True)
        return httpx2.Response(status, json=body, headers={"Date": date, **headers})

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.answer(request)


class FakeMarket(FakeBinance):
    """Los seis pares, con los filtros grabados de BTC, salvo DOGE, que tiene los suyos."""

    def __init__(self) -> None:
        super().__init__()
        self.pairs = {name: BITCOIN | {"symbol": name} for name in OPERATING_SYMBOLS}
        self.pairs["DOGEUSDT"] = DOGE
        self.tickers = {raw["symbol"]: raw for raw in TICKERS}
        self.answer = self.respond

    def respond(self, request: httpx2.Request) -> httpx2.Response:
        names = json.loads(request.url.params["symbols"])
        if not self.pairs.keys() >= set(names):
            return self.reply({"code": -1121, "msg": "Invalid symbol."}, 400)
        if request.url.path.endswith("exchangeInfo"):
            return self.reply({"symbols": [self.pairs[name] for name in names]})
        return self.reply([self.tickers[name] for name in names])

    def times_asked(self, path: str) -> int:
        return sum(request.url.path.endswith(path) for request in self.requests)


class FakeSync(CandleSync):
    """No descarga nada. Con `release` sin activar, se queda a medias."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, Timeframe]] = []
        self.release = Event()
        self.release.set()
        self.error: Exception | None = None

    def run(self, symbol: str, timeframe: Timeframe) -> SyncReport:
        self.asked.append((symbol, timeframe))
        self.release.wait(timeout=10)
        if self.error:
            raise self.error
        gap = Gap(RECORDED_AT, RECORDED_AT + timeframe.duration)
        return SyncReport(added=5, total=5, first=RECORDED_AT, last=RECORDED_AT, gaps=[gap])
