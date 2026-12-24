from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from atalayacoin.domain.trading.mode import Autonomy
from atalayacoin.domain.trading.settings import InvalidSettingsError, OperatingSettings
from atalayacoin.infrastructure.persistence.models import AuditLog, OperatingSettingsRow

ROW_ID = 1


class SqlSettingsRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def load(self) -> OperatingSettings:
        with Session(self._engine) as session:
            return _to_domain(_get_row(session))

    def update(
        self, change: Callable[[OperatingSettings], OperatingSettings], at: datetime
    ) -> OperatingSettings:
        with Session(self._engine) as session, session.begin():
            # Escribir antes de leer reserva el turno: otro cambio espera a que termine este.
            session.execute(update(OperatingSettingsRow).values(id=ROW_ID))
            row = _get_row(session)
            current = _to_domain(row)
            updated = change(current)

            before, after = asdict(current), asdict(updated)
            changed = [name for name in after if after[name] != before[name]]
            if not changed:
                return updated
            if row is None:
                session.add(OperatingSettingsRow(id=ROW_ID, **after))
            else:
                for name in changed:
                    setattr(row, name, after[name])
            details = {
                name: {"previous": _as_text(before[name]), "new": _as_text(after[name])}
                for name in changed
            }
            session.add(AuditLog(at=at, action="settings_changed", details=details))
            return updated


def _get_row(session: Session) -> OperatingSettingsRow | None:
    try:
        return session.get(OperatingSettingsRow, ROW_ID)
    except ValueError as error:  # un valor escrito a mano que no corresponde a su columna
        raise InvalidSettingsError(str(error)) from error


def _to_domain(row: OperatingSettingsRow | None) -> OperatingSettings:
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


def _as_text(value: object) -> str | None:
    return None if value is None else str(value)
