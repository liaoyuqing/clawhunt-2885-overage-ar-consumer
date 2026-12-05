'''Seed the local integration stubs for a manual demo run.'''
from __future__ import annotations

import argparse
import uuid
from datetime import date

from sqlalchemy import select

from app.config import load_settings
from app.db import get_session_factory
from app.models import ContractRef, SpaceRef

DEMO_ORG = uuid.UUID('3c8a5d10-8a41-4b2e-9f5a-3d9d2f5b7a01')
DEMO_SITE = uuid.UUID('0b6f2c33-6d90-4d18-9a7e-2a5c8f1d4b02')
DEMO_SPACES = (
    (uuid.UUID('5a1e0c44-1f2b-4a51-8c7d-6e3b9a2f8c11'), '云栖会议室 A', 'meeting_room'),
    (uuid.UUID('7d2b4a90-3c58-4e61-b0a9-1f6d8c2e5a22'), '青竹洽谈室 B', 'negotiation_room'),
    (uuid.UUID('9f4c6b21-5a73-4c08-8e2d-0b7a1d9f3c33'), '静音录音间 1', 'recording_studio'),
)


def main() -> int:
    parser = argparse.ArgumentParser(description='Seed stub contract and space rows.')
    parser.add_argument('--database-url', default=None)
    args = parser.parse_args()
    settings = load_settings()
    url = args.database_url or settings.database_url
    factory = get_session_factory(url)
    with factory() as session:
        existing = session.scalars(
            select(ContractRef).where(ContractRef.org_id == DEMO_ORG)
        ).first()
        if existing is None:
            session.add(
                ContractRef(
                    org_id=DEMO_ORG,
                    site_id=DEMO_SITE,
                    contract_no='HT-2026-0088',
                    status='active',
                    effective_from=date(2026, 1, 1),
                    effective_to=date(2027, 12, 31),
                    plan_code='standard',
                    created_by='seed-script',
                )
            )
        for space_id, name, kind in DEMO_SPACES:
            if session.get(SpaceRef, space_id) is None:
                session.add(
                    SpaceRef(
                        id=space_id,
                        org_id=DEMO_ORG,
                        site_id=DEMO_SITE,
                        space_name=name,
                        space_kind=kind,
                        created_by='seed-script',
                    )
                )
        session.commit()
        contracts = session.scalars(select(ContractRef)).all()
        spaces = session.scalars(select(SpaceRef)).all()
        print('seeded contract_refs=%d space_refs=%d' % (len(contracts), len(spaces)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
