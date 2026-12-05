'''Reusable payload and stub-data builders shared by the test modules.'''
from __future__ import annotations

import copy
import uuid
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from app.models import ContractRef, SpaceRef

ORG_A = uuid.UUID('3c8a5d10-8a41-4b2e-9f5a-3d9d2f5b7a01')
ORG_B = uuid.UUID('b7d2e4f6-1a3c-4d5e-8f90-2c4b6a8d0e03')
SITE = uuid.UUID('0b6f2c33-6d90-4d18-9a7e-2a5c8f1d4b02')
SPACE_MEETING = uuid.UUID('5a1e0c44-1f2b-4a51-8c7d-6e3b9a2f8c11')
SPACE_NEGOTIATION = uuid.UUID('7d2b4a90-3c58-4e61-b0a9-1f6d8c2e5a22')
SPACE_RECORDING = uuid.UUID('9f4c6b21-5a73-4c08-8e2d-0b7a1d9f3c33')
CONTRACT_NO = 'HT-2026-0088'

BASE_ITEMS = [
    {
        'space_id': str(SPACE_MEETING),
        'space_name': '云栖会议室 A',
        'space_kind': 'meeting_room',
        'booking_id': 'BK-20261105-0001',
        'session_start': '2026-11-05T01:00:00Z',
        'session_end': '2026-11-05T03:00:00Z',
        'billable_minutes': 120,
        'unit_price_cents': 12000,
        'amount_cents': 24000,
    },
    {
        'space_id': str(SPACE_NEGOTIATION),
        'space_name': '青竹洽谈室 B',
        'space_kind': 'negotiation_room',
        'booking_id': 'BK-20261112-0007',
        'session_start': '2026-11-12T06:30:00Z',
        'session_end': '2026-11-12T08:00:00Z',
        'billable_minutes': 90,
        'unit_price_cents': 8000,
        'amount_cents': 12000,
    },
    {
        'space_id': str(SPACE_RECORDING),
        'space_name': '静音录音间 1',
        'space_kind': 'recording_studio',
        'booking_id': 'BK-20261121-0013',
        'session_start': '2026-11-21T02:00:00Z',
        'session_end': '2026-11-21T03:00:00Z',
        'billable_minutes': 60,
        'unit_price_cents': 20000,
        'amount_cents': 20000,
    },
]


def make_event(**overrides) -> dict:
    '''Three-item overage event whose item sum equals the billed total (56000 cents).'''
    event = {
        'event_id': 'evt-20261201-0001',
        'event_type': 'booking.overage_confirmed',
        'version': 1,
        'occurred_at': '2026-12-01T02:15:00Z',
        'org_id': str(ORG_A),
        'site_id': str(SITE),
        'billing_month': '2026-11',
        'currency': 'CNY',
        'total_amount_cents': 56000,
        'items': copy.deepcopy(BASE_ITEMS),
        'confirmed_by': 'finance-bot',
        'source': 'S2-SPACE',
    }
    event.update(overrides)
    return event


def seed_active_contract(
    session_factory: sessionmaker[Session],
    org_id: uuid.UUID = ORG_A,
    *,
    contract_no: str = CONTRACT_NO,
    effective_from: date = date(2026, 1, 1),
    effective_to: date | None = date(2027, 12, 31),
    status: str = 'active',
) -> uuid.UUID:
    '''Insert one contract_refs row and return its id.'''
    contract_id = uuid.uuid4()
    with session_factory() as session:
        session.add(
            ContractRef(
                id=contract_id,
                org_id=org_id,
                site_id=SITE,
                contract_no=contract_no,
                status=status,
                effective_from=effective_from,
                effective_to=effective_to,
                plan_code='standard',
                created_by='test-fixture',
            )
        )
        session.commit()
    return contract_id


def seed_spaces(session_factory: sessionmaker[Session], org_id: uuid.UUID = ORG_A) -> None:
    '''Insert the S2-SPACE stub rows used by item_details enrichment.'''
    rows = [
        (SPACE_MEETING, '云栖会议室 A', 'meeting_room'),
        (SPACE_NEGOTIATION, '青竹洽谈室 B', 'negotiation_room'),
        (SPACE_RECORDING, '静音录音间 1', 'recording_studio'),
    ]
    with session_factory() as session:
        for space_id, name, kind in rows:
            session.add(
                SpaceRef(
                    id=space_id,
                    org_id=org_id,
                    site_id=SITE,
                    space_name=name,
                    space_kind=kind,
                    created_by='test-fixture',
                )
            )
        session.commit()
