from datetime import UTC, datetime, timedelta
from enum import StrEnum

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
CLOSE_MARGIN = timedelta(seconds=2)  # para que Binance termine de escribir la vela


class Timeframe(StrEnum):
    M15 = "15m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"

    @property
    def duration(self) -> timedelta:
        return _DURATIONS[self]

    def open_time(self, moment: datetime) -> datetime:
        """Apertura de la vela que contiene ese momento. Las velas se cuentan en UTC."""
        return moment - (moment - EPOCH) % self.duration

    def closed_until(self, now: datetime) -> datetime:
        """Las velas que abren antes de este momento ya cerraron."""
        return self.open_time(now - CLOSE_MARGIN)


_DURATIONS = {
    Timeframe.M15: timedelta(minutes=15),
    Timeframe.H1: timedelta(hours=1),
    Timeframe.H4: timedelta(hours=4),
    Timeframe.D1: timedelta(days=1),
}
