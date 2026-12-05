'''AC4: item sum differing from the billed total is rejected and raises exactly one alert.'''
from __future__ import annotations

import json
import logging

from sqlalchemy import func, select

from app.models import AlertLog, Installment, OverageReceipt, Plan
from tests.factories import make_event

EVENTS_URL = '/api/v1/events/booking.overage-confirmed'
ALERT_LOGGER = 'billing.alerts'


def _mismatched_event() -> dict:
    event = make_event()
    event['items'][2]['amount_cents'] = 18000
    event['total_amount_cents'] = 56000
    return event


def test_ac4_mismatch_is_rejected_with_one_alert(client, session_factory, stub_data, caplog):
    event = _mismatched_event()
    assert sum(item['amount_cents'] for item in event['items']) == 54000

    with caplog.at_level(logging.WARNING, logger=ALERT_LOGGER):
        response = client.post(EVENTS_URL, json=event)

    assert response.status_code == 422
    detail = response.json()['detail']
    assert detail['code'] == 'OVERAGE_AMOUNT_MISMATCH'
    assert detail['items_total_cents'] == 54000
    assert detail['total_amount_cents'] == 56000

    alert_records = [record for record in caplog.records if record.name == ALERT_LOGGER]
    assert len(alert_records) == 1
    assert alert_records[0].levelno == logging.WARNING
    assert alert_records[0].alert['alert_code'] == 'OVERAGE_AMOUNT_MISMATCH'
    assert alert_records[0].alert['detail']['items_total_cents'] == 54000

    with session_factory() as session:
        alerts = session.scalars(select(AlertLog)).all()
        assert len(alerts) == 1
        assert alerts[0].alert_code == 'OVERAGE_AMOUNT_MISMATCH'
        assert alerts[0].severity == 'warning'
        assert alerts[0].event_id == event['event_id']
        assert alerts[0].billing_month.isoformat() == '2026-11-01'
        assert session.scalar(select(func.count()).select_from(Installment)) == 0
        assert session.scalar(select(func.count()).select_from(Plan)) == 0
        assert session.scalar(select(func.count()).select_from(OverageReceipt)) == 0


def test_ac4_mismatch_alert_reaches_the_jsonl_sink(client, session_factory, stub_data, monkeypatch, tmp_path):
    sink = tmp_path / 'alerts.jsonl'
    monkeypatch.setenv('ALERT_LOG_PATH', str(sink))

    response = client.post(EVENTS_URL, json=_mismatched_event())

    assert response.status_code == 422
    lines = [line for line in sink.read_text(encoding='utf-8').splitlines() if line.strip()]
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record['alert_code'] == 'OVERAGE_AMOUNT_MISMATCH'
    assert record['severity'] == 'warning'
    assert record['detail']['items_total_cents'] == 54000
    assert record['detail']['total_amount_cents'] == 56000


def test_ac4_valid_redelivery_does_not_add_another_alert(client, session_factory, stub_data):
    assert client.post(EVENTS_URL, json=make_event()).status_code == 201
    assert client.post(EVENTS_URL, json=_mismatched_event()).status_code == 422
    assert client.post(EVENTS_URL, json=make_event()).status_code == 200

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(AlertLog)) == 1
