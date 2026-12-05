'''Engine, session factory and dependency helpers.'''
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy import event as sa_event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import load_settings

_ENGINES: dict[str, Engine] = {}
_FACTORIES: dict[str, sessionmaker[Session]] = {}


def _apply_sqlite_pragmas(engine: Engine) -> None:
    @sa_event.listens_for(engine, 'connect')
    def _on_connect(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute('PRAGMA foreign_keys=ON')
        cursor.execute('PRAGMA busy_timeout=15000')
        cursor.close()


def build_engine(database_url: str) -> Engine:
    kwargs: dict[str, Any] = {'future': True, 'pool_pre_ping': True}
    if database_url.startswith('sqlite'):
        kwargs['connect_args'] = {'check_same_thread': False, 'timeout': 30}
    engine = create_engine(database_url, **kwargs)
    if database_url.startswith('sqlite'):
        _apply_sqlite_pragmas(engine)
    return engine


def get_engine(database_url: str | None = None) -> Engine:
    url = database_url or load_settings().database_url
    engine = _ENGINES.get(url)
    if engine is None:
        engine = build_engine(url)
        _ENGINES[url] = engine
    return engine


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    url = database_url or load_settings().database_url
    factory = _FACTORIES.get(url)
    if factory is None:
        factory = sessionmaker(bind=get_engine(url), expire_on_commit=False, future=True)
        _FACTORIES[url] = factory
    return factory


def reset_engine_cache() -> None:
    '''Drop cached engines and factories (tests switch DATABASE_URL often).'''
    for engine in _ENGINES.values():
        engine.dispose()
    _ENGINES.clear()
    _FACTORIES.clear()


@contextmanager
def session_scope(database_url: str | None = None) -> Iterator[Session]:
    session = get_session_factory(database_url)()
    try:
        yield session
    finally:
        session.close()
