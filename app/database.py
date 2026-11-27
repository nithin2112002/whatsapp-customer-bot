"""SQLAlchemy engine / session plumbing."""
from __future__ import annotations

import logging
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .config import get_settings


log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def configure_engine(url: str | None = None, **overrides) -> Engine:
    """(Re)build the global engine. Tests call this with an in-memory SQLite URL."""
    global _engine, _session_factory
    url = url or get_settings().database_url
    opts: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        opts["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:") or ":memory:" in url:
            opts["poolclass"] = StaticPool
    else:
        opts.update(pool_recycle=280, pool_size=5, max_overflow=10)
    opts.update(overrides)
    _engine = create_engine(url, **opts)
    _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        configure_engine()
    assert _engine is not None
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        configure_engine()
    assert _session_factory is not None
    return _session_factory


def get_db() -> Iterator[Session]:
    """FastAPI dependency."""
    with get_session_factory()() as session:
        yield session


def ensure_columns() -> None:
    """create_all() never alters existing tables. Add any columns introduced by newer versions of the
    models (as NULLable) so an older database keeps working after an upgrade. Never raises."""
    from sqlalchemy import inspect, text

    try:
        engine = get_engine()
        insp = inspect(engine)
        existing = set(insp.get_table_names())
        for table in Base.metadata.sorted_tables:
            if table.name not in existing:
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = col.type.compile(dialect=engine.dialect)
                try:
                    with engine.begin() as conn:
                        conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl} NULL"))
                    log.info("Added missing column %s.%s", table.name, col.name)
                except Exception:
                    log.warning("Could not add column %s.%s", table.name, col.name, exc_info=True)
    except Exception:
        log.warning("Column check skipped", exc_info=True)


def init_db() -> None:
    from . import models  # noqa: F401  (register tables on Base.metadata)

    Base.metadata.create_all(get_engine())
    ensure_columns()
