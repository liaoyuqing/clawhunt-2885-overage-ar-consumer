'''Shared fixtures: file-backed SQLite, ORM sessions and the FastAPI test client.'''
from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app import db as db_module
from app.main import app
from app.models import Base
from tests.factories import ORG_A, seed_active_contract, seed_spaces


@pytest.fixture()
def sqlite_url(tmp_path, monkeypatch) -> Iterator[str]:
    '''File-backed SQLite per test so two threads share one database.'''
    url = 'sqlite+pysqlite:///' + (tmp_path / 'billing.db').as_posix()
    monkeypatch.setenv('DATABASE_URL', url)
    monkeypatch.setenv('BILLING_DUE_DAY', '10')
    monkeypatch.setenv('BILLING_DUE_MONTH_OFFSET', '1')
    monkeypatch.delenv('ALERT_LOG_PATH', raising=False)
    db_module.reset_engine_cache()
    Base.metadata.create_all(db_module.get_engine(url))
    yield url
    db_module.reset_engine_cache()


@pytest.fixture()
def session_factory(sqlite_url: str) -> sessionmaker[Session]:
    return db_module.get_session_factory(sqlite_url)


@pytest.fixture()
def client(sqlite_url: str) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def stub_data(session_factory: sessionmaker[Session]) -> str:
    '''Active contract for ORG_A plus the S2-SPACE stub rows; returns contract no.'''
    seed_active_contract(session_factory, ORG_A)
    seed_spaces(session_factory, ORG_A)
    return 'HT-2026-0088'
