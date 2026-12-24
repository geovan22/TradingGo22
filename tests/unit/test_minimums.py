from decimal import Decimal

import pytest

from atalayacoin.domain.risk.minimums import min_capital, min_order


@pytest.mark.parametrize(
    ("minimum", "stop", "risk", "capital"),
    [
        ("5", "0.02", "0.01", "12"),
        ("5", "0.04", "0.01", "24"),
        ("1", "0.02", "0.01", "2.4"),
        ("1", "0.04", "0.01", "4.8"),
        ("5", "0.04", "0.007", "34.29"),  # 34,2857…: hacia arriba, para que alcance
    ],
)
def test_minimum_capital(minimum: str, stop: str, risk: str, capital: str) -> None:
    assert min_capital(Decimal(minimum), Decimal(stop), Decimal(risk)) == Decimal(capital)


@pytest.mark.parametrize(("minimum", "order"), [("5", "6"), ("1", "1.2"), ("0.33", "0.4")])
def test_minimum_order(minimum: str, order: str) -> None:
    assert min_order(Decimal(minimum)) == Decimal(order)
