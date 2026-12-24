import sys
from pathlib import Path

import pytest

from atalayacoin import download
from atalayacoin.application.candles import CandleSync, SyncReport
from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.ports.market_data import MarketDataError


def test_a_pair_that_fails_does_not_stop_the_others(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    done = []

    def run(_sync: CandleSync, symbol: str, timeframe: Timeframe) -> SyncReport:
        if symbol == "NOEXISTE":
            raise MarketDataError("Invalid symbol.")
        done.append((symbol, timeframe))
        return SyncReport(added=0, total=0, first=None, last=None, gaps=[])

    monkeypatch.setattr(CandleSync, "run", run)
    monkeypatch.setattr(sys, "argv", ["download", "NOEXISTE", "ethusdt", "--timeframe", "1h"])

    with pytest.raises(SystemExit) as exit_:
        download.main()

    assert exit_.value.code == 1
    assert done == [("ETHUSDT", Timeframe.H1)]
    assert "Invalid symbol." in capsys.readouterr().out


def test_a_badly_written_pair_is_explained(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["download", "BTC/USDT"])

    with pytest.raises(SystemExit) as exit_:
        download.main()

    assert exit_.value.code == 1
    assert "no es el nombre de un par" in capsys.readouterr().out


def test_without_network_nothing_is_saved(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "argv", ["download", "BTCUSDT"])

    with pytest.raises(SystemExit) as exit_:
        download.main()

    assert exit_.value.code == 1
    assert not (tmp_path / "data").exists()
