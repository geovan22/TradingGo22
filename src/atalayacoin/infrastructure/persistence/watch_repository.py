from collections.abc import Collection

from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from atalayacoin.domain.market.timeframe import Timeframe
from atalayacoin.domain.market.watch import Purpose, WatchConfig
from atalayacoin.infrastructure.persistence.models import WatchConfigRow


class SqlWatchRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def load(self) -> list[WatchConfig]:
        with Session(self._engine) as session:
            return [
                WatchConfig(
                    id=row.id,
                    symbol=row.symbol,
                    timeframe=Timeframe(row.timeframe),
                    purpose=Purpose(row.purpose),
                    active=row.active,
                )
                for row in session.scalars(select(WatchConfigRow).order_by(WatchConfigRow.id))
            ]

    def activate(self, symbols: Collection[str], timeframe: Timeframe, purpose: Purpose) -> None:
        same = (
            WatchConfigRow.symbol.in_(symbols),
            WatchConfigRow.timeframe == timeframe,
            WatchConfigRow.purpose == purpose,
        )
        with Session(self._engine) as session, session.begin():
            # Escribir antes de leer reserva el turno: otro cambio espera a que termine este.
            session.execute(update(WatchConfigRow).where(*same).values(active=True))
            existing = set(session.scalars(select(WatchConfigRow.symbol).where(*same)))
            session.add_all(
                WatchConfigRow(symbol=name, timeframe=timeframe, purpose=purpose, active=True)
                for name in symbols
                if name not in existing
            )

    def deactivate(self, config_id: int) -> None:
        with Session(self._engine) as session, session.begin():
            session.execute(
                update(WatchConfigRow).where(WatchConfigRow.id == config_id).values(active=False)
            )
