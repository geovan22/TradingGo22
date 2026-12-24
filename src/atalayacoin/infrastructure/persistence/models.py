"""Tablas de la app.

`Base` vive aquí, junto a las tablas, para que Alembic no pueda cargarla sin verlas todas.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, ClassVar

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    MetaData,
    String,
    UniqueConstraint,
)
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


class SymbolRow(Base):
    """Un par y sus filtros. Los campos son los de `Symbol` y `SymbolFilters`."""

    __tablename__ = "symbols"

    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    base_asset: Mapped[str] = mapped_column(String(16))
    quote_asset: Mapped[str] = mapped_column(String(16))
    trading: Mapped[bool]
    price_step: Mapped[Decimal]
    min_price: Mapped[Decimal]
    max_price: Mapped[Decimal]
    quantity_step: Mapped[Decimal]
    min_quantity: Mapped[Decimal]
    max_quantity: Mapped[Decimal]
    min_notional: Mapped[Decimal]
    buy_price_down: Mapped[Decimal]
    buy_price_up: Mapped[Decimal]
    sell_price_down: Mapped[Decimal]
    sell_price_up: Mapped[Decimal]
    max_stop_orders: Mapped[int]
    updated_at: Mapped[datetime]


class WatchConfigRow(Base):
    """Criptos que se siguen. Los campos son los de `WatchConfig`."""

    __tablename__ = "watch_configs"
    __table_args__ = (UniqueConstraint("symbol", "timeframe", "purpose"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("symbols.name"))
    timeframe: Mapped[str] = mapped_column(String(8))
    purpose: Mapped[str] = mapped_column(String(16))
    active: Mapped[bool]


class AuditLog(Base):
    """Cambios de modo, de límites y uso del botón de parada. Solo se agregan filas."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime]
    action: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSON)
