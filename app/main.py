'''HTTP entry point: POST /api/v1/events/booking.overage-confirmed.'''
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Response
from sqlalchemy.orm import Session, sessionmaker

from .config import Settings, load_settings
from .consumer import handle_event
from .db import get_session_factory
from .schemas import IngestResponse, OverageConfirmedEvent

app = FastAPI(
    title='Overage Service Fee Consumer',
    version='1.0.0',
    description='Consumes booking.overage_confirmed and creates service_fee installments.',
)


def get_settings() -> Settings:
    return load_settings()


def get_session_factory_dep() -> sessionmaker[Session]:
    return get_session_factory(load_settings().database_url)


@app.get('/healthz')
def healthz() -> dict[str, str]:
    return {'status': 'ok', 'service': 'overage-service-fee-consumer'}


@app.post(
    '/api/v1/events/booking.overage-confirmed',
    response_model=IngestResponse,
    status_code=201,
)
def consume_overage_confirmed(
    event: OverageConfirmedEvent,
    response: Response,
    settings: Settings = Depends(get_settings),
    factory: sessionmaker[Session] = Depends(get_session_factory_dep),
) -> IngestResponse:
    outcome = handle_event(event.model_dump(mode='json'), session_factory=factory, settings=settings)
    if outcome.status == 'rejected':
        raise HTTPException(status_code=422, detail=outcome.detail)
    if outcome.status == 'duplicate':
        response.status_code = 200
    return IngestResponse(
        status=outcome.status,
        event_id=outcome.event_id,
        billing_month=outcome.billing_month,
        amount_cents=outcome.amount_cents,
        plan_id=outcome.plan_id,
        plan_source=outcome.plan_source,
        installment_id=outcome.installment_id,
        due_date=outcome.due_date,
        duplicate_of=outcome.duplicate_of,
        message=outcome.message,
    )
