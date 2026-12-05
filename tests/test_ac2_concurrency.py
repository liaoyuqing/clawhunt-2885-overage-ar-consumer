'''AC2 (concurrency): two simultaneous deliveries must yield exactly one installment.'''
from __future__ import annotations

import threading

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.models import Installment, OverageReceipt, Plan
from tests.factories import make_event

EVENTS_URL = '/api/v1/events/booking.overage-confirmed'


def test_ac2_two_concurrent_deliveries_create_exactly_one_installment(
    sqlite_url, session_factory, stub_data
):
    event = make_event()
    barrier = threading.Barrier(2)
    lock = threading.Lock()
    results: list[tuple[int, dict]] = []

    def deliver() -> None:
        with TestClient(app) as thread_client:
            barrier.wait(timeout=20)
            response = thread_client.post(EVENTS_URL, json=event)
            with lock:
                results.append((response.status_code, response.json()))

    threads = [threading.Thread(target=deliver) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert len(results) == 2, results
    assert sorted(code for code, _body in results) == [200, 201]
    assert sorted(body['status'] for _code, body in results) == ['created', 'duplicate']

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Installment)) == 1
        assert session.scalar(select(func.count()).select_from(OverageReceipt)) == 1
        assert session.scalar(select(func.count()).select_from(Plan)) == 1
        installment = session.scalars(select(Installment)).one()
        assert installment.amount_cents == 56000
        assert installment.item_count == 3
