from collections.abc import Mapping
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from atalayacoin.domain.ports.settings_repository import SettingChange
from atalayacoin.domain.trading.mode import Autonomy
from atalayacoin.domain.trading.settings import InvalidSettingsError, OperatingSettings
from atalayacoin.infrastructure.persistence.models import AuditLog, OperatingSettingsRow

ROW_ID = 1


class SqlSettingsRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def load(self) -> OperatingSettings:
        with Session(self._engine) as session:
            row = session.get(OperatingSettingsRow, ROW_ID)
            if row is None:
                return OperatingSettings()
            if row.autonomy not in Autonomy:
                raise InvalidSettingsError(f"autonomy no admite el valor {row.autonomy!r}")
            return OperatingSettings(
                autonomy=Autonomy(row.autonomy),
                shadow_enabled=row.shadow_enabled,
                capital_limit_usdt=row.capital_limit_usdt,
                max_order_usdt=row.max_order_usdt,
                risk_per_trade=row.risk_per_trade,
                telegram_chat_id=row.telegram_chat_id,
            )

    def save(self, changes: Mapping[str, SettingChange], at: datetime) -> None:
        with Session(self._engine) as session, session.begin():
            row = session.get(OperatingSettingsRow, ROW_ID)
            if row is None:
                row = OperatingSettingsRow(id=ROW_ID, **asdict(OperatingSettings()))
                session.add(row)
            # Solo lo que cambió, para no pisar otro cambio hecho a la vez.
            for name, change in changes.items():
                setattr(row, name, change.new)
            session.add(
                AuditLog(
                    at=at,
                    action="settings_changed",
                    details={
                        name: {"previous": _as_text(change.previous), "new": _as_text(change.new)}
                        for name, change in changes.items()
                    },
                )
            )


def _as_text(value: object) -> str | None:
    return None if value is None else str(value)
