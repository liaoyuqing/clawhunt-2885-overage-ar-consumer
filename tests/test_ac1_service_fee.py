'''AC1: a 3-item overage event yields one service_fee installment equal to the item sum.'''
from __future__ import annotations

from sqlalchemy import select

from app.models import Installment, OverageReceipt, Plan
from tests.factories import make_event

EVENTS_URL = '/api/v1/events/booking.overage-confirmed'


def test_ac1_three_items_create_one_service_fee_installment(client, session_factory, stub_data):
    event = make_event()
    expected_total = sum(item['amount_cents'] for item in event['items'])
    assert expected_total == 56000

    response = client.post(EVENTS_URL, json=event)

    assert response.status_code == 201
    body = response.json()
    assert body['status'] == 'created'
    assert body['amount_cents'] == expected_total

    with session_factory() as session:
        installments = session.scalars(select(Installment)).all()
        assert len(installments) == 1
        installment = installments[0]
        assert installment.fee_type == 'service_fee'
        assert installment.amount_cents == expected_total
        assert installment.item_count == 3
        assert len(installment.item_details) == 3
        assert sum(line['amount_cents'] for line in installment.item_details) == expected_total
        assert installment.billing_month.isoformat() == '2026-11-01'
        assert installment.due_date.isoformat() == '2026-12-10'
        assert installment.status == 'open'
        assert installment.currency == 'CNY'

        plan = session.get(Plan, installment.plan_id)
        assert plan is not None
        assert plan.source == 'contract'
        assert plan.contract_no == 'HT-2026-0088'
        assert plan.billing_month.isoformat() == '2026-11-01'
        assert plan.total_amount_cents == expected_total

        receipt = session.scalars(select(OverageReceipt)).one()
        assert receipt.installment_id == installment.id
        assert receipt.item_count == 3
        assert receipt.total_amount_cents == expected_total


def test_ac1_item_details_carry_space_session_and_price(client, session_factory, stub_data):
    response = client.post(EVENTS_URL, json=make_event())
    assert response.status_code == 201

    with session_factory() as session:
        installment = session.scalars(select(Installment)).one()
        first = installment.item_details[0]
        assert first['space_id'] == '5a1e0c44-1f2b-4a51-8c7d-6e3b9a2f8c11'
        assert first['space_name'] == '云栖会议室 A'
        assert first['space_kind'] == 'meeting_room'
        assert first['booking_id'] == 'BK-20261105-0001'
        assert first['billable_minutes'] == 120
        assert first['unit_price_cents'] == 12000
        assert first['amount_cents'] == 24000
        assert first['session_start'].startswith('2026-11-05T01:00:00')
        assert first['session_end'].startswith('2026-11-05T03:00:00')
        assert [line['space_kind'] for line in installment.item_details] == [
            'meeting_room',
            'negotiation_room',
            'recording_studio',
        ]


def test_ac1_due_date_follows_environment_configuration(client, session_factory, stub_data, monkeypatch):
    monkeypatch.setenv('BILLING_DUE_DAY', '15')
    monkeypatch.setenv('BILLING_DUE_MONTH_OFFSET', '2')

    response = client.post(EVENTS_URL, json=make_event())

    assert response.status_code == 201
    assert response.json()['due_date'] == '2027-01-15'
    with session_factory() as session:
        installment = session.scalars(select(Installment)).one()
        assert installment.due_date.isoformat() == '2027-01-15'
