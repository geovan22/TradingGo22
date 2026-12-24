from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from atalayacoin.application.settings import update_settings
from atalayacoin.domain.ports.settings_repository import SettingChange
from atalayacoin.domain.trading.mode import Autonomy
from atalayacoin.domain.trading.settings import InvalidSettingsError, OperatingSettings

NOW = datetime(2026, 12, 24, 6, 0, tzinfo=UTC)


class FixedClock:
    def now(self) -> datetime:
        return NOW


class MemoryRepository:
    def __init__(self) -> None:
        self.settings = OperatingSettings()
        self.saved: list[tuple[Mapping[str, SettingChange], datetime]] = []

    def load(self) -> OperatingSettings:
        return self.settings

    def save(self, changes: Mapping[str, SettingChange], at: datetime) -> None:
        self.settings = replace(self.settings, **{n: c.new for n, c in changes.items()})
        self.saved.append((changes, at))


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
    ],
)
def test_dangerous_values_are_rejected(name: str, value: Any) -> None:
    with pytest.raises(InvalidSettingsError, match=name):
        replace(OperatingSettings(), **{name: value})


def test_update_saves_only_what_changed_with_its_time() -> None:
    repository = MemoryRepository()

    updated = update_settings(
        repository,
        FixedClock(),
        {"max_order_usdt": Decimal(5), "risk_per_trade": Decimal("0.010")},
    )

    assert updated.max_order_usdt == Decimal(5)
    assert repository.saved == [({"max_order_usdt": SettingChange(None, Decimal(5))}, NOW)]


@pytest.mark.parametrize("values", [{}, {"autonomy": Autonomy.MANUAL}])
def test_update_without_changes_saves_nothing(values: dict[str, Any]) -> None:
    repository = MemoryRepository()

    update_settings(repository, FixedClock(), values)

    assert repository.saved == []


def test_an_invalid_value_cancels_the_whole_update() -> None:
    repository = MemoryRepository()

    with pytest.raises(InvalidSettingsError):
        update_settings(
            repository,
            FixedClock(),
            {"max_order_usdt": Decimal(5), "risk_per_trade": Decimal("0.5")},
        )

    assert repository.saved == []
