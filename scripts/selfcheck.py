'''Deterministic offline self-check for the overage consumer (no pytest, no network).

Creates a throwaway SQLite database, seeds the contract/space stubs, then drives
the four acceptance behaviours through the real handle_event entry point and
prints one line per check. Exit code 0 means every check passed.
'''
from __future__ import annotations

import json
import sys
import tempfile
import uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import func, select  # noqa: E402

from app.config import Settings
from app.consumer import handle_event
from app.db import build_engine, get_session_factory, reset_engine_cache
from app.models import AlertLog, Base, ContractRef, Installment, Plan, SpaceRef

EVENTS = ROOT / 'events'

DEMO_ORG = uuid.UUID('3c8a5d10-8a41-4b2e-9f5a-3d9d2f5b7a01')
DEMO_SITE = uuid.UUID('0b6f2c33-6d90-4d18-9a7e-2a5c8f1d4b02')
DEMO_SPACES = (
    (uuid.UUID('5a1e0c44-1f2b-4a51-8c7d-6e3b9a2f8c11'), 'meeting room A', 'meeting_room'),
    (uuid.UUID('7d2b4a90-3c58-4e61-b0a9-1f6d8c2e5a22'), 'negotiation room B', 'negotiation_room'),
    (uuid.UUID('9f4c6b21-5a73-4c08-8e2d-0b7a1d9f3c33'), 'recording studio 1', 'recording_studio'),
)


def load(name: str) -> dict:
    return json.loads((EVENTS / name).read_text(encoding='utf-8'))


def seed(factory) -> None:
    with factory() as session:
        session.add(
            ContractRef(
                org_id=DEMO_ORG,
                site_id=DEMO_SITE,
                contract_no='HT-2026-0088',
                status='active',
                effective_from=date(2026, 1, 1),
                effective_to=date(2027, 12, 31),
                plan_code='standard',
                created_by='selfcheck',
            )
        )
        for space_id, name, kind in DEMO_SPACES:
            session.add(
                SpaceRef(
                    id=space_id,
                    org_id=DEMO_ORG,
                    site_id=DEMO_SITE,
                    space_name=name,
                    space_kind=kind,
                    created_by='selfcheck',
                )
            )
        session.commit()


def counts(factory) -> tuple[int, int, int]:
    with factory() as session:
        return (
            session.scalar(select(func.count()).select_from(Installment)) or 0,
            session.scalar(select(func.count()).select_from(Plan)) or 0,
            session.scalar(select(func.count()).select_from(AlertLog)) or 0,
        )


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix='overage-selfcheck-'))
    url = 'sqlite+pysqlite:///' + (tmp / 'selfcheck.db').as_posix()
    reset_engine_cache()
    Base.metadata.create_all(build_engine(url))
    factory = get_session_factory(url)
    seed(factory)
    settings = Settings(
        database_url=url,
        due_day=10,
        due_month_offset=1,
        alert_log_path=None,
        actor='selfcheck',
    )

    checks = 0
    sample = load('overage_confirmed.sample.json')
    first = handle_event(sample, session_factory=factory, settings=settings)
    assert first.status == 'created', first
    assert first.amount_cents == 56000, first
    assert first.due_date == date(2026, 12, 10), first.due_date
    assert first.plan_source == 'contract', first.plan_source
    assert counts(factory) == (1, 1, 0), counts(factory)
    checks += 1
    print('[AC1] status=%s amount_cents=%d due=%s plan_source=%s installments=1'
          % (first.status, first.amount_cents, first.due_date, first.plan_source))

    second = handle_event(sample, session_factory=factory, settings=settings)
    assert second.status == 'duplicate', second
    assert second.installment_id == first.installment_id, second
    assert counts(factory) == (1, 1, 0), counts(factory)
    checks += 1
    print('[AC2] status=%s same_installment=%s installments=1'
          % (second.status, second.installment_id == first.installment_id))

    mismatch = load('overage_confirmed.mismatch.sample.json')
    rejected = handle_event(mismatch, session_factory=factory, settings=settings)
    assert rejected.status == 'rejected', rejected
    assert rejected.detail['code'] == 'OVERAGE_AMOUNT_MISMATCH', rejected.detail
    assert counts(factory) == (1, 1, 1), counts(factory)
    checks += 1
    print('[AC4] status=%s code=%s alerts=1 installments_unchanged=1'
          % (rejected.status, rejected.detail['code']))

    ad_hoc = load('overage_confirmed.ad_hoc.sample.json')
    third = handle_event(ad_hoc, session_factory=factory, settings=settings)
    assert third.status == 'created', third
    assert third.plan_source == 'ad_hoc', third.plan_source
    assert counts(factory) == (2, 2, 1), counts(factory)
    checks += 1
    print('[AC3] status=%s plan_source=%s installments=2 plans=2 alerts=1'
          % (third.status, third.plan_source))

    print('RESULT: selfcheck passed %d/4 checks on a throwaway SQLite database' % checks)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
