from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import Engine, ForeignKey, inspect, make_url, select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.schema import CreateTable

from atalayacoin.infrastructure.persistence.database import build_engine, check_foreign_keys, ping
from atalayacoin.infrastructure.persistence.models import Base

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


class SampleBase(DeclarativeBase):
    """Mismos tipos y nombres que la app, sin agregar tablas a sus migraciones."""

    metadata = type(Base.metadata)(naming_convention=Base.metadata.naming_convention)
    type_annotation_map = Base.type_annotation_map


class Parent(SampleBase):
    __tablename__ = "parent"
    id: Mapped[int] = mapped_column(primary_key=True)
    price: Mapped[Decimal | None]
    at: Mapped[datetime | None]


class Child(SampleBase):
    __tablename__ = "child"
    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int] = mapped_column(ForeignKey("parent.id"))


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = build_engine(f"sqlite:///{(tmp_path / 'nueva' / 'test.db').as_posix()}")
    SampleBase.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.mark.parametrize(
    "value",
    ["0.1", "0.00000001", "1E-8", "12345678901234567890.123456789012345678", "-0.3", "0", "1E+5"],
)
def test_decimals_are_exact(engine: Engine, value: str) -> None:
    with Session(engine) as session, session.begin():
        session.add(Parent(id=1, price=Decimal(value)))

    with Session(engine) as session:
        price = session.get_one(Parent, 1).price

    assert isinstance(price, Decimal)
    assert price == Decimal(value)


@pytest.mark.parametrize(
    "value",
    [0.1, 1, "0.1", Decimal("NaN"), Decimal("Infinity"), Decimal("1E-19"), Decimal("1E+20")],
)
def test_values_that_are_not_exact_money_are_rejected(engine: Engine, value: object) -> None:
    with Session(engine) as session:
        session.add(Parent(id=1, price=value))
        with pytest.raises(StatementError):
            session.flush()


def test_negative_zero_is_stored_as_zero(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(Parent(id=1, price=Decimal("-0.00")))

    with Session(engine) as session:
        assert session.scalar(select(Parent.id).where(Parent.price == Decimal(0))) == 1


def test_dates_come_back_in_utc(engine: Engine) -> None:
    guatemala = timezone(timedelta(hours=-6))
    with Session(engine) as session, session.begin():
        session.add(Parent(id=1, at=NOW.astimezone(guatemala)))

    with Session(engine) as session:
        at = session.get_one(Parent, 1).at

    assert at == NOW
    assert at is not None
    assert at.tzinfo is UTC


def test_dates_without_time_zone_are_rejected(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(Parent(id=1, at=NOW.replace(tzinfo=None)))
        with pytest.raises(StatementError):
            session.flush()


def test_empty_values_stay_empty(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(Parent(id=1))

    with Session(engine) as session:
        row = session.get_one(Parent, 1)
        assert (row.price, row.at) == (None, None)


def test_foreign_keys_are_enforced(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(Child(id=1, parent_id=99))
        with pytest.raises(IntegrityError):
            session.flush()


def test_table_changes_are_undone_with_the_transaction(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("CREATE TABLE a_medias (id INTEGER)"))
        connection.rollback()

    assert "a_medias" not in inspect(engine).get_table_names()


def test_same_models_give_exact_types_in_postgresql() -> None:
    ddl = str(
        CreateTable(Parent.metadata.tables["parent"]).compile(
            dialect=make_url("postgresql://").get_dialect()()
        )
    )

    assert "price NUMERIC(38, 18)" in ddl
    assert "at TIMESTAMP WITH TIME ZONE" in ddl


def test_ping(engine: Engine) -> None:
    ping(engine)


def test_rows_without_their_parent_are_detected(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{(tmp_path / 'fk.db').as_posix()}", foreign_keys=False)
    SampleBase.metadata.create_all(engine)

    with Session(engine) as session:
        check_foreign_keys(session.connection())
        session.add(Child(id=1, parent_id=99))
        session.flush()
        with pytest.raises(RuntimeError, match="child"):
            check_foreign_keys(session.connection())
    engine.dispose()
