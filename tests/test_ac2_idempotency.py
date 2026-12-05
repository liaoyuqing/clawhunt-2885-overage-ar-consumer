'''AC2: redelivering the same org-month never creates a second service fee.'''
from __future__ import annotations

from sqlalchemy import func, select

from app.models import Installment, OverageReceipt, Plan
from tests.factories import make_event

EVENTS_URL = '/api/v1/events/booking.overage-confirmed'


def test_ac2_second_delivery_is_duplicate(client, session_factory, stub_data):
    event = make_event()

    first = client.post(EVENTS_URL, json=event)
    second = client.post(EVENTS_URL, json=event)

    assert first.status_code == 201
    assert first.json()['status'] == 'created'
    assert second.status_code == 200
    assert second.json()['status'] == 'duplicate'
    assert second.json()['installment_id'] == first.json()['installment_id']
    assert second.json()['duplicate_of'] == first.json()['installment_id']

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Installment)) == 1
        assert session.scalar(select(func.count()).select_from(OverageReceipt)) == 1
        assert session.scalar(select(func.count()).select_from(Plan)) == 1


def test_ac2_new_event_id_for_same_month_is_still_duplicate(client, session_factory, stub_data):
    first = client.post(EVENTS_URL, json=make_event())
    redelivered = make_event(event_id='evt-20261201-0009')
    second = client.post(EVENTS_URL, json=redelivered)

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()['status'] == 'duplicate'
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Installment)) == 1


def test_ac2_soft_deleted_installment_still_returns_duplicate(client, session_factory, stub_data):
    from datetime import datetime, timezone

    event = make_event()
    first = client.post(EVENTS_URL, json=event)
    assert first.status_code == 201

    with session_factory() as session:
        receipt = session.scalars(select(OverageReceipt)).one()
        installment = session.get(Installment, receipt.installment_id)
        installment.deleted_at = datetime.now(timezone.utc)
        session.commit()

    second = client.post(EVENTS_URL, json=event)

    assert second.status_code == 200
    assert second.json()['status'] == 'duplicate'
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Installment)) == 1