from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from atalayacoin.domain.trading.mode import Autonomy
from atalayacoin.domain.trading.settings import InvalidSettingsError, OperatingSettings


def test_initial_values_do_not_allow_trading() -> None:
    settings = OperatingSettings()

    assert settings.autonomy is Autonomy.MANUAL
    assert settings.risk_per_trade == Decimal("0.01")
    assert settings.missing_to_trade == ("capital_limit_usdt", "max_order_usdt")


def test_nothing_is_missing_with_both_amounts() -> None:
    settings = OperatingSettings(capital_limit_usdt=Decimal(20), max_order_usdt=Decimal(5))

    assert settings.missing_to_trade == ()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("risk_per_trade", Decimal("0.02")),
        ("risk_per_trade", Decimal("0.00000001")),
        ("capital_limit_usdt", Decimal("1000000000")),
        ("max_order_usdt", Decimal("0.100000000000")),
        ("telegram_chat_id", 123456789),
    ],
)
def test_valid_values(name: str, value: Any) -> None:
    assert getattr(replace(OperatingSettings(), **{name: value}), name) == value


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("risk_per_trade", Decimal("0.0201")),
        ("risk_per_trade", Decimal("1")),
        ("risk_per_trade", Decimal("0")),
        ("risk_per_trade", Decimal("-0.01")),
        ("risk_per_trade", Decimal("0.000000001")),
        ("capital_limit_usdt", Decimal("0")),
        ("capital_limit_usdt", Decimal("NaN")),
        ("capital_limit_usdt", Decimal("Infinity")),
        ("capital_limit_usdt", Decimal("1E+30")),
        ("max_order_usdt", Decimal("-5")),
        ("max_order_usdt", Decimal("0")),
        ("telegram_chat_id", -100123),
        ("telegram_chat_id", 0),
        ("telegram_chat_id", 2**70),
        ("telegram_chat_id", True),
        ("telegram_chat_id", 1.5),
    ],
)
def test_dangerous_values_are_rejected(name: str, value: Any) -> None:
    with pytest.raises(InvalidSettingsError, match=name):
        replace(OperatingSettings(), **{name: value})
