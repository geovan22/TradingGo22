"""Historial masivo, con archivos grabados de Binance el 2026-12-24."""

import hashlib
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import httpx2
import pytest

from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.ports.market_data import MarketDataError
from atalayacoin.infrastructure.binance.archive import BinanceArchive

FIXTURES = Path(__file__).parents[1] / "fixtures" / "binance"
FOLDER = "/data/spot/monthly/klines/BTCUSDT/1d"
NOVEMBER = datetime(2026, 11, 1, tzinfo=UTC)
FILE = f"{FOLDER}/BTCUSDT-1d-2026-11.zip"


class FakeSite:
    def __init__(self) -> None:
        self.files = {
            f"{FOLDER}/{path.name}": path.read_bytes() for path in FIXTURES.glob("*.zip*")
        }
        self.status = 404

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        assert request.url.host == "data.binance.vision"
        if request.url.path in self.files:
            return httpx2.Response(200, content=self.files[request.url.path])
        return httpx2.Response(self.status)

    def publish(self, content: bytes) -> None:
        self.files[FILE] = content
        self.files[f"{FILE}.CHECKSUM"] = f"{hashlib.sha256(content).hexdigest()}  x.zip".encode()


@pytest.fixture
def site() -> FakeSite:
    return FakeSite()


@pytest.fixture
def archive(site: FakeSite) -> Iterator[BinanceArchive]:
    archive = BinanceArchive(httpx2.MockTransport(site.handle))
    yield archive
    archive.close()


@pytest.mark.parametrize(
    ("first_day", "count"),
    [(datetime(2024, 12, 1, tzinfo=UTC), 31), (NOVEMBER, 30)],
    ids=["milisegundos", "microsegundos"],
)
def test_a_whole_month(archive: BinanceArchive, first_day: datetime, count: int) -> None:
    candles = archive.month("BTCUSDT", Timeframe.D1, first_day)

    assert [c.open_time for c in candles] == [first_day + timedelta(days=i) for i in range(count)]


def test_the_values_are_exact(archive: BinanceArchive, site: FakeSite) -> None:
    with ZipFile(BytesIO(site.files[FILE])) as file:
        row = file.read("BTCUSDT-1d-2026-11.csv").decode().splitlines()[0].split(",")

    first = archive.month("BTCUSDT", Timeframe.D1, NOVEMBER)[0]

    assert [first.open, first.high, first.low, first.close] == [Decimal(v) for v in row[1:5]]
    assert (first.volume, first.quote_volume) == (Decimal(row[5]), Decimal(row[7]))
    assert (first.trades, first.taker_buy_volume) == (int(row[8]), Decimal(row[9]))


def test_an_unpublished_month_is_empty(archive: BinanceArchive) -> None:
    assert archive.month("BTCUSDT", Timeframe.D1, datetime(2026, 12, 1, tzinfo=UTC)) == []


def test_without_checksum_the_file_is_not_used(archive: BinanceArchive, site: FakeSite) -> None:
    del site.files[f"{FILE}.CHECKSUM"]

    assert archive.month("BTCUSDT", Timeframe.D1, NOVEMBER) == []


def test_a_damaged_file_is_discarded(
    archive: BinanceArchive, site: FakeSite, caplog: pytest.LogCaptureFixture
) -> None:
    site.files[FILE] = site.files[FILE][:-1]

    assert archive.month("BTCUSDT", Timeframe.D1, NOVEMBER) == []
    assert "SHA-256" in str(vars(caplog.records[0])["reason"])


def zipped(text: str) -> bytes:
    content = BytesIO()
    with ZipFile(content, "w") as file:
        file.writestr("BTCUSDT-1d-2026-11.csv", text)
    return content.getvalue()


ROW = "1793491200000000,2,3,1,2,10,1793577599999999,20,5,6,12,0"


@pytest.mark.parametrize(
    "content",
    [
        b"esto no es un zip",
        zipped("otra,forma"),
        zipped(f"{ROW}\n{ROW}"),
        zipped(ROW.replace(",2,3,1,", ",2,3,9,")),
        zipped(ROW.replace("1793491200000000", "1793491200000001")),
        zipped(ROW.replace("1793491200000000", "1796083200000000")),
    ],
    ids=["no es zip", "otra forma", "repetida", "imposible", "a deshora", "otro mes"],
)
def test_untrustworthy_content_is_discarded(
    archive: BinanceArchive, site: FakeSite, content: bytes
) -> None:
    site.publish(zipped(ROW))
    assert len(archive.month("BTCUSDT", Timeframe.D1, NOVEMBER)) == 1

    site.publish(content)
    assert archive.month("BTCUSDT", Timeframe.D1, NOVEMBER) == []


def test_other_answers_are_an_error(archive: BinanceArchive, site: FakeSite) -> None:
    site.files.clear()
    site.status = 503

    with pytest.raises(MarketDataError, match="503"):
        archive.month("BTCUSDT", Timeframe.D1, NOVEMBER)


def test_no_connection() -> None:
    archive = BinanceArchive()  # la red está bloqueada en las pruebas

    with pytest.raises(MarketDataError, match="ConnectError"):
        archive.month("BTCUSDT", Timeframe.D1, NOVEMBER)
    archive.close()
