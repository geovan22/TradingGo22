"""Datos públicos de Binance. No necesita clave."""

import json
import logging
from collections.abc import Collection
from datetime import datetime, timedelta
from decimal import Decimal
from email.utils import parsedate_to_datetime
from typing import Any

import httpx2

from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.symbol import Symbol, SymbolFilters
from atalayacoin.domain.market.timeframe import EPOCH, Timeframe
from atalayacoin.domain.ports.clock import Clock
from atalayacoin.domain.ports.market_data import (
    MarketDataError,
    RateLimitedError,
    UnknownSymbolError,
)
from atalayacoin.infrastructure.binance.klines import (
    MILLISECOND,
    UNEXPECTED,
    read_candles,
    to_decimal,
)

BASE_URL = "https://data-api.binance.vision/api/v3/"
PAGE_SIZE = 1000  # el máximo que admite Binance
DEFAULT_WAIT_SECONDS = 60
UNKNOWN_SYMBOL = ('"code":-1121', '"code":-1100')  # no existe, o tiene caracteres no válidos

logger = logging.getLogger(__name__)


class BinanceMarketData:
    def __init__(self, clock: Clock, transport: httpx2.BaseTransport | None = None) -> None:
        self._clock = clock
        self._client = httpx2.Client(
            base_url=BASE_URL,
            timeout=10,
            transport=transport or httpx2.HTTPTransport(retries=2),  # solo si no logra conectar
        )
        self._blocked_until: datetime | None = None

    def close(self) -> None:
        self._client.close()

    def ping(self) -> None:
        self._get("ping", timeout=3)

    def symbols(self, names: Collection[str]) -> list[Symbol]:
        if not names:
            return []  # sin nombres, Binance enviaría los miles que tiene
        response = self._get(
            "exchangeInfo", {"symbols": _as_list(names), "showPermissionSets": "false"}
        )
        try:
            return [_to_symbol(raw) for raw in response.json()["symbols"]]
        except UNEXPECTED as error:
            raise _unexpected("los filtros", error) from error

    def daily_volumes(self, names: Collection[str]) -> dict[str, Decimal]:
        if not names:
            return {}
        response = self._get("ticker/24hr", {"symbols": _as_list(names), "type": "MINI"})
        try:
            found = {raw["symbol"]: to_decimal(raw["quoteVolume"]) for raw in response.json()}
            return {name: found[name] for name in names}
        except UNEXPECTED as error:
            raise _unexpected("los volúmenes", error) from error

    def candles(
        self, symbol: str, timeframe: Timeframe, start: datetime, end: datetime
    ) -> list[Candle]:
        found: list[Candle] = []
        while start < end:
            asked_at = self._clock.now()
            response = self._get(
                "klines",
                {
                    "symbol": symbol,
                    "interval": timeframe.value,
                    "startTime": (start - EPOCH) // MILLISECOND,
                    "endTime": (end - EPOCH) // MILLISECOND - 1,  # Binance lo incluye
                    "limit": PAGE_SIZE,
                },
            )
            try:
                rows = response.json()
                # Si el reloj del equipo está adelantado, la hora de Binance evita tomar por
                # cerrada la vela en formación.
                now = min(asked_at, parsedate_to_datetime(response.headers["Date"]))
                closed_until = timeframe.closed_until(now)
                page = list(read_candles(rows, timeframe, start, end, closed_until))
            except UNEXPECTED as error:
                raise _unexpected(f"las velas de {symbol} en {timeframe}", error) from error
            found += page
            if len(rows) < PAGE_SIZE or not page:
                break
            start = page[-1].open_time + timeframe.duration
        return found

    def _get(
        self, path: str, params: dict[str, Any] | None = None, timeout: float = 10
    ) -> httpx2.Response:
        now = self._clock.now()
        if self._blocked_until and now < self._blocked_until:
            raise RateLimitedError(self._blocked_until)
        try:
            response = self._client.get(path, params=params, timeout=timeout)
        except httpx2.RequestError as error:
            raise MarketDataError(f"Binance no responde: {type(error).__name__}") from error

        if response.status_code in (418, 429):
            # Insistir alarga el bloqueo, así que se deja de preguntar hasta la hora indicada.
            wait = response.headers.get("Retry-After", "")
            seconds = int(wait) if wait.isdecimal() else DEFAULT_WAIT_SECONDS
            self._blocked_until = now + timedelta(seconds=seconds)
            logger.error(
                "Binance pidió dejar de preguntar",
                extra={"status": response.status_code, "until": self._blocked_until.isoformat()},
            )
            raise RateLimitedError(self._blocked_until)
        if response.status_code == 451:
            raise MarketDataError("Binance no atiende desde esta ubicación (451)")
        if response.status_code == 400 and any(code in response.text for code in UNKNOWN_SYMBOL):
            raise UnknownSymbolError(f"Binance no tiene ese par: {response.text[:200]}")
        if response.status_code != 200:
            raise MarketDataError(
                f"Binance respondió {response.status_code}: {response.text[:200]}"
            )
        return response


def _as_list(names: Collection[str]) -> str:
    return json.dumps(sorted(names), separators=(",", ":"))


def _to_symbol(raw: dict[str, Any]) -> Symbol:
    filters = {item["filterType"]: item for item in raw["filters"]}
    price, quantity = filters["PRICE_FILTER"], filters["LOT_SIZE"]
    distance = filters["PERCENT_PRICE_BY_SIDE"]
    return Symbol(
        name=raw["symbol"],
        base_asset=raw["baseAsset"],
        quote_asset=raw["quoteAsset"],
        trading=raw["status"] == "TRADING" and raw["isSpotTradingAllowed"],
        filters=SymbolFilters(
            price_step=to_decimal(price["tickSize"]),
            min_price=to_decimal(price["minPrice"]),
            max_price=to_decimal(price["maxPrice"]),
            quantity_step=to_decimal(quantity["stepSize"]),
            min_quantity=to_decimal(quantity["minQty"]),
            max_quantity=to_decimal(quantity["maxQty"]),
            min_notional=to_decimal(filters["NOTIONAL"]["minNotional"]),
            buy_price_down=to_decimal(distance["bidMultiplierDown"]),
            buy_price_up=to_decimal(distance["bidMultiplierUp"]),
            sell_price_down=to_decimal(distance["askMultiplierDown"]),
            sell_price_up=to_decimal(distance["askMultiplierUp"]),
            max_stop_orders=filters["MAX_NUM_ALGO_ORDERS"]["maxNumAlgoOrders"],
        ),
    )


def _unexpected(what: str, error: Exception) -> MarketDataError:
    return MarketDataError(f"No se entienden {what} que envió Binance: {error!r}")
