import pytest

from atalayacoin.domain.trading.mode import TradingMode, resolve_mode


@pytest.mark.parametrize(
    ("requested", "confirmed", "expected", "warns"),
    [
        (False, False, TradingMode.DEMO, False),
        (True, False, TradingMode.DEMO, True),
        (False, True, TradingMode.DEMO, True),
        (True, True, TradingMode.LIVE, False),
    ],
)
def test_live_needs_both_conditions(
    requested: bool, confirmed: bool, expected: TradingMode, warns: bool
) -> None:
    decision = resolve_mode(live_requested=requested, live_confirmed=confirmed)

    assert decision.mode is expected
    assert (decision.warning is not None) is warns
