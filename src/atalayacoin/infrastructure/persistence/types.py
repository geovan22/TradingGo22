"""Tipos de columna que guardan lo mismo en SQLite y en PostgreSQL."""

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Context, Decimal, DecimalException, Inexact, InvalidOperation

from sqlalchemy import Boolean, DateTime, Dialect, Numeric, String
from sqlalchemy.types import TypeDecorator, TypeEngine

DIGITS = 38
DECIMALS = 18
_STEP = Decimal(1).scaleb(-DECIMALS)
# Falla en vez de redondear.
_EXACT = Context(prec=DIGITS, traps=[InvalidOperation, Inexact])


class ExactDecimal(TypeDecorator[Decimal]):
    """Decimal sin pasar por float.

    SQLite no tiene decimales exactos, así que allí se guarda como texto. Por eso ordenar,
    comparar o sumar estas columnas se hace en Python, no en SQL: como texto, "9" > "10".
    """

    impl = Numeric
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Decimal] | TypeEngine[str]:
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(DIGITS + 2))
        return dialect.type_descriptor(Numeric(DIGITS, DECIMALS))

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> Decimal | str | None:
        if value is None:
            return None
        if not isinstance(value, Decimal):
            raise TypeError(f"se esperaba Decimal y llegó {type(value).__name__}")
        if not value.is_finite():
            raise ValueError("no se guardan valores infinitos ni NaN")
        # Mismo límite y misma escala en todas las bases, para que cambiar de una a otra no
        # altere ningún valor.
        try:
            exact = value.quantize(_STEP, context=_EXACT)
        except (InvalidOperation, Inexact):
            raise ValueError(f"no cabe en {DIGITS} dígitos con {DECIMALS} decimales") from None
        if exact.is_zero():
            exact = abs(exact)  # como texto, "-0" y "0" serían valores distintos
        return format(exact, "f") if dialect.name == "sqlite" else exact

    def process_result_value(self, value: Decimal | str | None, dialect: Dialect) -> Decimal | None:
        if value is None:
            return None
        # Sin los ceros de relleno: 50 vuelve como 50 y no como 50.000000000000000000.
        try:
            return Decimal(format(Decimal(value).normalize(_EXACT), "f"))
        except DecimalException:
            raise ValueError(f"{value!r} no es un número decimal válido") from None


class StrictBoolean(TypeDecorator[bool]):
    """SQLite deja escribir cualquier texto en una columna de sí o no, y "false" sería sí."""

    impl = Boolean
    cache_ok = True

    def result_processor(
        self, dialect: Dialect, coltype: object
    ) -> Callable[[object], bool | None]:
        return _read_boolean


def _read_boolean(value: object) -> bool | None:
    if value is None:
        return None
    if value not in (0, 1):
        raise ValueError(f"{value!r} no es 1 (sí) ni 0 (no)")
    return bool(value)


class UtcDateTime(TypeDecorator[datetime]):
    """Fecha y hora siempre en UTC. SQLite no guarda la zona horaria."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("la fecha no tiene zona horaria")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
