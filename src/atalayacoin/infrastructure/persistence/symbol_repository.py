from collections.abc import Collection
from dataclasses import asdict, fields
from datetime import datetime

from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from atalayacoin.domain.market.symbol import Symbol, SymbolFilters
from atalayacoin.infrastructure.persistence.models import SymbolRow


class SqlSymbolRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, symbols: Collection[Symbol], at: datetime) -> None:
        names = [symbol.name for symbol in symbols]
        with Session(self._engine) as session, session.begin():
            # Escribir antes de leer reserva el turno: otro cambio espera a que termine este.
            session.execute(
                update(SymbolRow).where(SymbolRow.name.in_(names)).values(updated_at=at)
            )
            for symbol in symbols:
                session.merge(_to_row(symbol, at))

    def load(self, names: Collection[str], updated_since: datetime) -> list[Symbol]:
        wanted = select(SymbolRow).where(
            SymbolRow.name.in_(names), SymbolRow.updated_at >= updated_since
        )
        with Session(self._engine) as session:
            return [_to_domain(row) for row in session.scalars(wanted)]


def _to_row(symbol: Symbol, at: datetime) -> SymbolRow:
    return SymbolRow(
        name=symbol.name,
        base_asset=symbol.base_asset,
        quote_asset=symbol.quote_asset,
        trading=symbol.trading,
        updated_at=at,
        **asdict(symbol.filters),
    )


def _to_domain(row: SymbolRow) -> Symbol:
    return Symbol(
        name=row.name,
        base_asset=row.base_asset,
        quote_asset=row.quote_asset,
        trading=row.trading,
        filters=SymbolFilters(
            **{field.name: getattr(row, field.name) for field in fields(SymbolFilters)}
        ),
    )
