"""Historial masivo de Binance: un archivo por par, temporalidad y mes. No necesita clave."""

import csv
import hashlib
import logging
from datetime import datetime, timedelta
from io import BytesIO
from zipfile import BadZipFile, ZipFile

import httpx2

from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.ports.market_data import MarketDataError
from atalayacoin.infrastructure.binance.klines import UNEXPECTED, read_candles

BASE_URL = "https://data.binance.vision/data/spot/monthly/klines/"

logger = logging.getLogger(__name__)


class BinanceArchive:
    def __init__(self, transport: httpx2.BaseTransport | None = None) -> None:
        self._client = httpx2.Client(
            base_url=BASE_URL,
            timeout=30,
            transport=transport or httpx2.HTTPTransport(retries=2),  # solo si no logra conectar
        )

    def close(self) -> None:
        self._client.close()

    def month(self, symbol: str, timeframe: Timeframe, first_day: datetime) -> list[Candle]:
        name = f"{symbol}-{timeframe}-{first_day:%Y-%m}.zip"
        content = self._get(f"{symbol}/{timeframe}/{name}")
        checksum = self._get(f"{symbol}/{timeframe}/{name}.CHECKSUM") if content else None
        if content is None or checksum is None:
            return []
        try:
            if checksum.decode().split()[0] != hashlib.sha256(content).hexdigest():
                raise ValueError("no coincide con su SHA-256")
            with ZipFile(BytesIO(content)) as file:
                rows = csv.reader(file.read(file.namelist()[0]).decode().splitlines())
            end = (first_day + timedelta(days=31)).replace(day=1)
            return list(read_candles(rows, timeframe, first_day, end, closed_until=end))
        except (BadZipFile, *UNEXPECTED) as error:
            logger.warning("Archivo descartado", extra={"file": name, "reason": str(error)})
            return []

    def _get(self, path: str) -> bytes | None:
        try:
            response = self._client.get(path)
        except httpx2.RequestError as error:
            raise MarketDataError(
                f"El historial de Binance no responde: {type(error).__name__}"
            ) from error
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise MarketDataError(f"El historial de Binance respondió {response.status_code}")
        return response.content
