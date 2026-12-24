from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from atalayacoin.domain.market.candle import Candle, InvalidCandleError
from atalayacoin.domain.market.symbol import SymbolFilters
from atalayacoin.domain.market.timeframe import Timeframe

CANDLE = Candle(
    open_time=datetime(2026, 12, 24, 4, tzinfo=UTC),
    open=Decimal(100),
    high=Decimal(110),
    low=Decimal(90),
    close=Decimal(105),
    volume=Decimal(10),
    quote_volume=Decimal(1000),
    taker_buy_volume=Decimal(6),
    trades=50,
)


@pytest.mark.parametrize(
    ("timeframe", "expected"),
    [
        (Timeframe.M15, datetime(2026, 12, 24, 6, 45, tzinfo=UTC)),
        (Timeframe.H1, datetime(2026, 12, 24, 6, 0, tzinfo=UTC)),
        (Timeframe.H4, datetime(2026, 12, 24, 4, 0, tzinfo=UTC)),
        (Timeframe.D1, datetime(2026, 12, 24, 0, 0, tzinfo=UTC)),
    ],
)
def test_open_time_of_the_current_candle(timeframe: Timeframe, expected: datetime) -> None:
    assert timeframe.open_time(datetime(2026, 12, 24, 6, 59, 59, 999, tzinfo=UTC)) == expected
    assert timeframe.open_time(expected) == expected


def test_a_candle_without_movement_is_valid() -> None:
    price = Decimal(100)
    zero = Decimal(0)
    replace(
        CANDLE,
        open=price,
        high=price,
        low=price,
        close=price,
        volume=zero,
        quote_volume=zero,
        taker_buy_volume=zero,
        trades=0,
    )


@pytest.mark.parametrize(
    "change",
    [
        {"high": Decimal(104)},
        {"low": Decimal(101)},
        {"low": Decimal(0)},
        {"low": Decimal(-1)},
        {"close": Decimal("NaN")},
        {"high": Decimal("Infinity")},
        {"volume": Decimal(-1)},
        {"quote_volume": Decimal(-1)},
        {"taker_buy_volume": Decimal(11)},
        {"taker_buy_volume": Decimal(-1)},
        {"trades": -1},
        {"open_time": datetime(2026, 12, 24, 4)},  # noqa: DTZ001
        {"open_time": datetime(2026, 12, 24, 4, tzinfo=timezone(timedelta(hours=-6)))},
    ],
)
def test_impossible_candles_are_rejected(change: dict[str, Any]) -> None:
    with pytest.raises(InvalidCandleError, match="2026-12-24"):
        replace(CANDLE, **change)


@pytest.mark.parametrize("name", ["price_step", "quantity_step", "min_notional"])
@pytest.mark.parametrize("value", ["0", "-1", "NaN"])
def test_filters_need_steps_and_minimum(name: str, value: str) -> None:
    one = Decimal(1)
    valid = SymbolFilters(
        price_step=one,
        min_price=one,
        max_price=one,
        quantity_step=one,
        min_quantity=one,
        max_quantity=one,
        min_notional=one,
        buy_price_down=one,
        buy_price_up=one,
        sell_price_down=one,
        sell_price_up=one,
        max_stop_orders=5,
    )

    change: dict[str, Any] = {name: Decimal(value)}

    with pytest.raises(ValueError, match=name):
        replace(valid, **change)
