'''Event contract: the published JSON Schema and the Pydantic model reject bad payloads.'''
from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError
from sqlalchemy import func, select

from app.models import AlertLog, Installment
from app.schemas import OverageConfirmedEvent
from tests.factories import make_event

ROOT = Path(__file__).resolve().parents[1]
EVENTS_DIR = ROOT / 'events'
SCHEMA = json.loads((EVENTS_DIR / 'overage_confirmed.schema.json').read_text(encoding='utf-8'))
SAMPLE_FILES = (
    'overage_confirmed.sample.json',
    'overage_confirmed.mismatch.sample.json',
    'overage_confirmed.ad_hoc.sample.json',
)
EVENTS_URL = '/api/v1/events/booking.overage-confirmed'


def _validate(payload: dict) -> list:
    validator = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
    return sorted(validator.iter_errors(payload), key=lambda error: list(error.path))


def test_contract_schema_accepts_every_shipped_sample():
    for name in SAMPLE_FILES:
        payload = json.loads((EVENTS_DIR / name).read_text(encoding='utf-8'))
        assert _validate(payload) == [], name


def test_contract_schema_rejects_missing_required_field():
    payload = json.loads((EVENTS_DIR / SAMPLE_FILES[0]).read_text(encoding='utf-8'))
    del payload['total_amount_cents']
    assert _validate(payload)


def test_contract_schema_rejects_non_integer_and_negative_cents():
    payload = json.loads((EVENTS_DIR / SAMPLE_FILES[0]).read_text(encoding='utf-8'))
    payload['items'][0]['amount_cents'] = 1234.5
    assert _validate(payload)
    payload['items'][0]['amount_cents'] = -1
    assert _validate(payload)


def test_contract_pydantic_model_rejects_unknown_fields():
    payload = make_event()
    payload['unexpected'] = True

    with pytest.raises(ValidationError) as excinfo:
        OverageConfirmedEvent.model_validate(payload)

    assert [error['type'] for error in excinfo.value.errors()] == ['extra_forbidden']


def test_contract_pydantic_model_rejects_float_cents():
    payload = make_event()
    payload['total_amount_cents'] = 56000.0
    with pytest.raises(ValidationError) as excinfo:
        OverageConfirmedEvent.model_validate(payload)
    assert [error['type'] for error in excinfo.value.errors()] == ['int_type']

    payload = make_event()
    payload['items'][0]['amount_cents'] = 24000.0
    with pytest.raises(ValidationError) as item_excinfo:
        OverageConfirmedEvent.model_validate(payload)
    assert item_excinfo.value.errors()[0]['loc'] == ('items', 0, 'amount_cents')


def test_contract_endpoint_rejects_payload_without_items_and_writes_no_alert(client, session_factory):
    payload = make_event()
    del payload['items']

    response = client.post(EVENTS_URL, json=payload)

    assert response.status_code == 422
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Installment)) == 0
        assert session.scalar(select(func.count()).select_from(AlertLog)) == 0


def test_contract_cli_consume_reports_created_then_duplicate(sqlite_url, stub_data, tmp_path):
    from app.cli import main
    from app.db import get_session_factory
    from app.models import Installment

    event_path = tmp_path / 'event.json'
    event_path.write_text(json.dumps(make_event()), encoding='utf-8')

    assert main(['--file', str(event_path)]) == 0
    assert main(['--file', str(event_path)]) == 0

    with get_session_factory(sqlite_url)() as session:
        count = session.scalar(select(func.count()).select_from(Installment))
        assert count == 1
