'''AC3: an org without an effective contract gets an independent source=ad_hoc plan.'''
from __future__ import annotations

from datetime import date

from sqlalchemy import select

from app.models import Installment, Plan
from tests.factories import ORG_B, make_event, seed_active_contract

EVENTS_URL = '/api/v1/events/booking.overage-confirmed'


def test_ac3_org_without_contract_gets_ad_hoc_plan(client, session_factory, stub_data):
    event = make_event(org_id=str(ORG_B))

    response = client.post(EVENTS_URL, json=event)

    assert response.status_code == 201
    body = response.json()
    assert body['status'] == 'created'
    assert body['plan_source'] == 'ad_hoc'

    with session_factory() as session:
        plan = session.scalars(select(Plan)).one()
        assert plan.source == 'ad_hoc'
        assert plan.contract_id is None
        assert plan.contract_no is None
        assert plan.billing_month.isoformat() == '2026-11-01'
        assert plan.total_amount_cents == 56000

        installment = session.scalars(select(Installment)).one()
        assert installment.plan_id == plan.id
        assert installment.fee_type == 'service_fee'
        assert installment.amount_cents == 56000


def test_ac3_expired_contract_is_not_effective(client, session_factory, stub_data):
    seed_active_contract(
        session_factory,
        ORG_B,
        contract_no='HT-2025-0042',
        effective_from=date(2025, 1, 1),
        effective_to=date(2026, 6, 30),
    )

    response = client.post(EVENTS_URL, json=make_event(org_id=str(ORG_B)))

    assert response.status_code == 201
    assert response.json()['plan_source'] == 'ad_hoc'
    with session_factory() as session:
        plan = session.scalars(select(Plan)).one()
        assert plan.source == 'ad_hoc'
        assert plan.contract_no is None


def test_ac3_second_month_reuses_the_ad_hoc_pattern_with_its_own_plan(client, session_factory, stub_data):
    november = make_event(org_id=str(ORG_B))
    december = make_event(
        org_id=str(ORG_B),
        event_id='evt-20261202-0004',
        occurred_at='2027-01-01T02:15:00Z',
        billing_month='2026-12',
    )

    assert client.post(EVENTS_URL, json=november).status_code == 201
    assert client.post(EVENTS_URL, json=december).status_code == 201

    with session_factory() as session:
        plans = session.scalars(select(Plan).order_by(Plan.billing_month)).all()
        assert [plan.source for plan in plans] == ['ad_hoc', 'ad_hoc']
        assert [plan.billing_month.isoformat() for plan in plans] == ['2026-11-01', '2026-12-01']
        installments = session.scalars(select(Installment).order_by(Installment.billing_month)).all()
        assert [row.due_date.isoformat() for row in installments] == ['2026-12-10', '2027-01-10']
