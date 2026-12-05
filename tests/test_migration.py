'''Alembic migration: upgrade creates the idempotency keys, downgrade removes them.'''
from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_TABLES = {
    'plans',
    'installments',
    'overage_receipts',
    'alert_logs',
    'contract_refs',
    'space_refs',
}


def _config() -> Config:
    config = Config(str(ROOT / 'alembic.ini'))
    config.set_main_option('script_location', str(ROOT / 'alembic'))
    return config


def _tables(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text("select name from sqlite_master where type='table'")
            ).scalars()
            return {name for name in rows if not name.startswith('sqlite_')}
    finally:
        engine.dispose()


def _unique_indexes(url: str, table: str) -> dict[str, str]:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text("select name, sql from sqlite_master where type='index' and tbl_name=:t"),
                {'t': table},
            ).all()
            return {name: (sql or '') for name, sql in rows}
    finally:
        engine.dispose()


def test_migration_upgrade_creates_business_tables_and_partial_unique_indexes(tmp_path, monkeypatch):
    url = 'sqlite+pysqlite:///' + (tmp_path / 'migration.db').as_posix()
    monkeypatch.setenv('DATABASE_URL', url)
    config = _config()

    command.upgrade(config, 'head')

    assert _tables(url) == EXPECTED_TABLES | {'alembic_version'}
    fee_index = _unique_indexes(url, 'installments')['uq_installments_service_fee_month']
    assert fee_index.startswith('CREATE UNIQUE INDEX')
    assert 'fee_type' in fee_index and 'deleted_at IS NULL' in fee_index
    plan_index = _unique_indexes(url, 'plans')['uq_plans_ad_hoc_month']
    assert 'source' in plan_index and 'deleted_at IS NULL' in plan_index

    command.downgrade(config, 'base')
    assert _tables(url) == {'alembic_version'}

    command.upgrade(config, 'head')
    assert _tables(url) == EXPECTED_TABLES | {'alembic_version'}