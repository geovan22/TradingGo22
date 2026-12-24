"""Dobles que usan varias pruebas."""

from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path
from typing import Any

import httpx2

FIXTURES = Path(__file__).parent / "fixtures" / "binance"
RECORDED_AT = datetime(2026, 12, 24, 6, 11, 25, tzinfo=UTC)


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
