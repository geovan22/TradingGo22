"""Lo que las pantallas calculan antes de dibujar."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from atalayacoin.application.candle_updates import CandleUpdate, UpdateState
from atalayacoin.application.candles import SyncReport
from atalayacoin.domain.market.candle import Candle
from atalayacoin.domain.market.gaps import Gap
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.market.watch import Purpose, WatchConfig
from atalayacoin.domain.trading.settings import InvalidSettingsError
from atalayacoin.ui.analysis import describe, describe_gaps
from atalayacoin.ui.chart import candle_chart, moment
from atalayacoin.ui.settings import to_decimal, to_text

START = datetime(2026, 12, 24, 4, tzinfo=UTC)
HOUR = timedelta(hours=1)


def config(active: bool = True) -> WatchConfig:
    return WatchConfig(
        id=1,
        symbol="BTCUSDT",
        timeframe=Timeframe.H4,
        purpose=Purpose.TRADING,
        active=active,
    )


def test_times_are_shown_in_guatemala_and_days_in_utc() -> None:
    assert moment(START, Timeframe.H4) == "23/12/2026 22:00"
    assert moment(START.replace(hour=0), Timeframe.D1) == "24/12/2026"


def test_the_chart_has_price_and_volume() -> None:
    candle = Candle(
        open_time=START,
        open=Decimal("1.5"),
        high=Decimal(3),
        low=Decimal(1),
        close=Decimal("2.5"),
        volume=Decimal(10),
        quote_volume=Decimal("20.4"),
        taker_buy_volume=Decimal(5),
        trades=3,
    )

    options = candle_chart([candle], Timeframe.H4)

    price, volume = options["series"]
    assert price["data"] == [[1.5, 2.5, 1.0, 3.0]]  # apertura, cierre, mínimo y máximo
    assert volume["data"] == [20.0]
    assert [axis["data"] for axis in options["xAxis"]] == [["23/12/2026 22:00"]] * 2
    assert options["dataZoom"][0]["start"] == 0


@pytest.mark.parametrize(
    ("active", "update", "text"),
    [
        (False, None, "Inactiva"),
        (True, None, "Activa"),
        (True, CandleUpdate(state=UpdateState.WAITING), "En espera"),
        (True, CandleUpdate(state=UpdateState.UPDATING), "Descargando"),
        (
            True,
            CandleUpdate(state=UpdateState.FAILED, reason="sin conexión"),
            "No se pudo descargar: sin conexión",
        ),
        (
            True,
            CandleUpdate(
                state=UpdateState.READY,
                report=SyncReport(added=1, total=6719, first=START, last=START, gaps=[]),
            ),
            "Al día · 6,719 velas",
        ),
    ],
)
def test_the_state_of_a_pair(active: bool, update: CandleUpdate | None, text: str) -> None:
    assert describe(config(active), update) == text


def test_a_pair_that_was_never_activated() -> None:
    assert describe(None, None) == "Inactiva"


def test_gaps_say_when_and_how_many() -> None:
    gaps = [Gap(START + i * 10 * HOUR, START + (i * 10 + 2) * HOUR) for i in range(7)]

    assert describe_gaps([], Timeframe.H1) == "Sin huecos"
    assert describe_gaps(gaps[:1], Timeframe.H1) == (
        "Velas que Binance no tiene: 23/12/2026 22:00 (2)"
    )
    assert describe_gaps(gaps, Timeframe.H1).endswith(" y 2 más")


@pytest.mark.parametrize(
    ("text", "value"), [("50.5", Decimal("50.5")), (" 20 ", Decimal(20)), ("", None), (" ", None)]
)
def test_written_numbers(text: str, value: Decimal | None) -> None:
    assert to_decimal(text, "Capital") == value


@pytest.mark.parametrize("text", ["50,5", "1,500", "cien", "1 000"])
def test_doubtful_numbers_are_not_guessed(text: str) -> None:
    with pytest.raises(InvalidSettingsError, match="Capital"):
        to_decimal(text, "Capital")


@pytest.mark.parametrize(
    ("value", "text"), [(None, ""), (Decimal("50.00"), "50"), (Decimal("1E+2"), "100")]
)
def test_numbers_are_written_without_padding(value: Decimal | None, text: str) -> None:
    assert to_text(value) == text
