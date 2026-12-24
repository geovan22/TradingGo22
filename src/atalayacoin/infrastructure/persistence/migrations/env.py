"""Punto de entrada de Alembic. Usa la misma configuración que la app."""

from typing import Any, Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext

from atalayacoin.infrastructure.config import load_settings
from atalayacoin.infrastructure.persistence.database import build_engine, check_foreign_keys
from atalayacoin.infrastructure.persistence.models import Base
from atalayacoin.infrastructure.persistence.types import ExactDecimal, StrictBoolean, UtcDateTime
from atalayacoin.infrastructure.structured_logging import configure_logging


def render_item(kind: str, item: Any, autogen: AutogenContext) -> str | Literal[False]:
    """Escribe los tipos propios junto con su import; sin él, la migración no se ejecuta."""
    if kind == "type" and isinstance(item, ExactDecimal | StrictBoolean | UtcDateTime):
        name = type(item).__name__
        autogen.imports.add(f"from {type(item).__module__} import {name}")
        return f"{name}()"
    return False


def run_migrations() -> None:
    settings = load_settings()
    configure_logging(settings.secret_values())
    # Para modificar una tabla, SQLite la copia y borra la original. Con las claves foráneas
    # activas, ese borrado se lleva las filas que dependen de ella.
    engine = build_engine(settings.database_url.get_secret_value(), foreign_keys=False)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                render_item=render_item,
                render_as_batch=True,  # SQLite no sabe modificar columnas: copia la tabla
                transactional_ddl=True,  # todo o nada, incluida la revisión final
            )
            with context.begin_transaction():
                context.run_migrations()
                check_foreign_keys(connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    raise SystemExit("El modo --sql no está disponible: las migraciones necesitan conexión")

run_migrations()
