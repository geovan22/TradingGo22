"""Conexión a la base de datos.

Se elige con DATABASE_URL. Lo propio de SQLite se queda en este archivo y en `types.py`; los
modelos no saben cuál se usa.
"""

from pathlib import Path
from sqlite3 import Connection as SQLiteConnection

from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine, create_engine, event, make_url, text

MIGRATIONS = Path(__file__).parent / "migrations"


def build_engine(database_url: str, *, foreign_keys: bool = True) -> Engine:
    """`foreign_keys=False` es solo para las migraciones, que terminan con su propia revisión."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return create_engine(url, pool_pre_ping=True)

    if url.database and url.database != ":memory:":
        Path(url.database).parent.mkdir(parents=True, exist_ok=True)

    def configure(connection: SQLiteConnection, _record: object) -> None:
        # Estos ajustes no tienen efecto dentro de una transacción.
        connection.autocommit = True
        connection.execute(f"PRAGMA foreign_keys = {'ON' if foreign_keys else 'OFF'}")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.autocommit = False

    # autocommit=False: toda lectura y escritura ocurre dentro de una transacción real.
    engine = create_engine(url, connect_args={"autocommit": False})
    event.listen(engine, "connect", configure)
    return engine


def check_foreign_keys(connection: Connection) -> None:
    """Falla si hay filas que apuntan a otra que no existe. Las demás bases lo revisan solas."""
    if connection.dialect.name != "sqlite":
        return
    broken = connection.execute(text("PRAGMA foreign_key_check")).all()
    if broken:
        tables = ", ".join(sorted({row[0] for row in broken}))
        raise RuntimeError(f"{len(broken)} filas quedaron sin su registro principal en: {tables}")


def migration_problem(engine: Engine) -> str | None:
    """Por qué la base de datos no sirve para este código, o None si está al día."""
    scripts = ScriptDirectory(str(MIGRATIONS))
    with engine.connect() as connection:
        current = set(MigrationContext.configure(connection).get_current_heads())
    if current == set(scripts.get_heads()):
        return None
    if current <= {script.revision for script in scripts.walk_revisions()}:
        return "La base de datos no está al día. Ejecutar antes: uv run alembic upgrade head"
    return "La base de datos es más nueva que el código. Actualizarlo antes: git pull"


def ping(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
