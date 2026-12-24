"""Tablas de la app.

`Base` vive aquí, junto a las tablas, para que Alembic no pueda cargarla sin verlas todas.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, ClassVar

from sqlalchemy import JSON, BigInteger, CheckConstraint, MetaData, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from atalayacoin.infrastructure.persistence.types import ExactDecimal, StrictBoolean, UtcDateTime


class Base(DeclarativeBase):
    # Sin nombres fijos, Alembic no puede modificar restricciones en SQLite.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_N_label)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map: ClassVar = {
        bool: StrictBoolean,
        Decimal: ExactDecimal,
        datetime: UtcDateTime,
    }


class OperatingSettingsRow(Base):
    """Una sola fila. Los campos son los de `OperatingSettings`, que valida sus límites."""

    __tablename__ = "operating_settings"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    autonomy: Mapped[str] = mapped_column(String(16))
    shadow_enabled: Mapped[bool]
    capital_limit_usdt: Mapped[Decimal | None]
    max_order_usdt: Mapped[Decimal | None]
    risk_per_trade: Mapped[Decimal]
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger)


class AuditLog(Base):
    """Cambios de modo, de límites y uso del botón de parada. Solo se agregan filas."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime]
    action: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSON)
