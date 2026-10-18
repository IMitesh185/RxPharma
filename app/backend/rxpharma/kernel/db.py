"""Database facade — SQLite with WAL, one connection factory, transactional
Unit of Work. Offline-first: a local file, nothing awaits a network (ADR-001).
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Single declarative metadata shared by kernel + every context."""


def make_engine(url: str):
    engine = create_engine(url, future=True)

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")       # durability + non-blocking reads
        cur.execute("PRAGMA synchronous=NORMAL;")     # Standards/Database §4
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA busy_timeout=5000;")      # background print drain shares the file
        cur.close()

    return engine


class Database:
    """Owns the engine + Session factory and the two access patterns:
    `session()` for reads, `begin()` for a single Unit-of-Work write tx."""

    def __init__(self, url: str) -> None:
        self.engine = make_engine(url)
        self._Session = sessionmaker(self.engine, future=True, expire_on_commit=False)

    def create_all(self) -> None:
        # Import side-effect: ensure all mapped tables are registered before create.
        from . import access as _access  # noqa: F401
        from . import devices as _devices  # noqa: F401
        from . import event_store as _es  # noqa: F401
        from . import integrity as _integrity  # noqa: F401
        from . import network as _network  # noqa: F401
        from . import projection as _proj  # noqa: F401
        from . import buses as _buses  # noqa: F401
        from ..contexts import admin as _admin  # noqa: F401
        from ..contexts import billing as _billing  # noqa: F401
        from ..contexts import compliance as _compliance  # noqa: F401
        from ..contexts import customer as _customer  # noqa: F401
        from ..contexts import delivery as _delivery  # noqa: F401
        from ..contexts import inventory as _inventory  # noqa: F401
        from ..contexts import messaging as _messaging  # noqa: F401
        from ..contexts import payments as _payments  # noqa: F401
        from ..contexts import printing as _printing  # noqa: F401
        from ..contexts import procurement as _procurement  # noqa: F401
        from ..contexts import receiving as _receiving  # noqa: F401
        from ..contexts import search as _search  # noqa: F401

        Base.metadata.create_all(self.engine)
        self.add_missing_columns()
        _es.install_immutability(self.engine)

    def add_missing_columns(self) -> list[str]:
        """Bring a database made by an older build up to the current tables: any column the code now
        has that the file lacks is added (never dropped, never changed). SQLite can add a column
        but not rebuild a table, so this is the whole migration story - new columns only, always with
        a default so old rows stay valid. Returns what it added, as 'table.column'."""
        from sqlalchemy import Boolean, Integer, inspect, text

        inspector = inspect(self.engine)
        added: list[str] = []
        with self.engine.begin() as conn:
            for table in Base.metadata.sorted_tables:
                if not inspector.has_table(table.name):
                    continue
                have = {c["name"] for c in inspector.get_columns(table.name)}
                for col in table.columns:
                    if col.name in have or col.primary_key:
                        continue
                    default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
                    if default is None and not col.nullable:
                        default = 0 if isinstance(col.type, (Integer, Boolean)) else ""
                    clause = ""
                    if default is not None:
                        clause = " DEFAULT " + (str(int(default)) if isinstance(default, (bool, int)) else
                                                "'" + str(default).replace("'", "''") + "'")
                    ddl = col.type.compile(dialect=self.engine.dialect)
                    conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl}{clause}'))
                    added.append(f"{table.name}.{col.name}")
        return added

    @contextmanager
    def session(self) -> Iterator[Session]:
        s = self._Session()
        try:
            yield s
        finally:
            s.close()

    @contextmanager
    def begin(self) -> Iterator[Session]:
        """One command = one transaction. All-or-nothing (Backend §1)."""
        s = self._Session()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()
