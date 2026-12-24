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
from atalayacoin.domain.ports.market_data import MarketDataError, RateLimitedError

BASE_URL = "https://data-api.binance.vision/api/v3/"
PAGE_SIZE = 1000  # el máximo que admite Binance
CLOSE_MARGIN = timedelta(seconds=2)  # para que Binance termine de escribir la vela
DEFAULT_WAIT_SECONDS = 60
MILLISECOND = timedelta(milliseconds=1)

# Lo que puede fallar al leer una respuesta con otra forma.
_UNEXPECTED = (ArithmeticError, LookupError, TypeError, ValueError)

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
        wanted = json.dumps(sorted(names), separators=(",", ":"))
        response = self._get("exchangeInfo", {"symbols": wanted, "showPermissionSets": "false"})
        try:
            return [_to_symbol(raw) for raw in response.json()["symbols"]]
        except _UNEXPECTED as error:
            raise _unexpected("los filtros", error) from error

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
                for row in rows:
                    opens = EPOCH + row[0] * MILLISECOND
                    if not start <= opens < end:
                        raise ValueError(f"la vela de {opens} está repetida o fuera de lo pedido")
                    start = opens + timeframe.duration
                    if start + CLOSE_MARGIN <= now:
                        found.append(_to_candle(opens, row))
            except _UNEXPECTED as error:
                raise _unexpected(f"las velas de {symbol} en {timeframe}", error) from error
            if len(rows) < PAGE_SIZE:
                break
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
        if response.status_code != 200:
            raise MarketDataError(
                f"Binance respondió {response.status_code}: {response.text[:200]}"
            )
        return response


def _to_candle(open_time: datetime, row: list[Any]) -> Candle:
    return Candle(
        open_time=open_time,
        open=_decimal(row[1]),
        high=_decimal(row[2]),
        low=_decimal(row[3]),
        close=_decimal(row[4]),
        volume=_decimal(row[5]),
        quote_volume=_decimal(row[7]),
        trades=row[8],
        taker_buy_volume=_decimal(row[9]),
    )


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
            price_step=_decimal(price["tickSize"]),
            min_price=_decimal(price["minPrice"]),
            max_price=_decimal(price["maxPrice"]),
            quantity_step=_decimal(quantity["stepSize"]),
            min_quantity=_decimal(quantity["minQty"]),
            max_quantity=_decimal(quantity["maxQty"]),
            min_notional=_decimal(filters["NOTIONAL"]["minNotional"]),
            buy_price_down=_decimal(distance["bidMultiplierDown"]),
            buy_price_up=_decimal(distance["bidMultiplierUp"]),
            sell_price_down=_decimal(distance["askMultiplierDown"]),
            sell_price_up=_decimal(distance["askMultiplierUp"]),
            max_stop_orders=filters["MAX_NUM_ALGO_ORDERS"]["maxNumAlgoOrders"],
        ),
    )


def _decimal(value: object) -> Decimal:
    # Binance envía los decimales como texto. Un número habría pasado por float.
    if not isinstance(value, str):
        raise TypeError(f"se esperaba un decimal como texto y llegó {value!r}")
    return Decimal(value)


def _unexpected(what: str, error: Exception) -> MarketDataError:
    return MarketDataError(f"No se entienden {what} que envió Binance: {error!r}")
