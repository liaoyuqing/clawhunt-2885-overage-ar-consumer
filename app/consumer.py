'''Core consumer: booking.overage_confirmed -> fee_type=service_fee installment.'''
from __future__ import annotations

import hashlib
import json
import logging
import time
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Literal

from pydantic import ValidationError
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from .alerts import ALERT_OVERAGE_AMOUNT_MISMATCH, emit_alert
from .config import Settings
from .integrations.contract_source import DEFAULT_CONTRACT_SOURCE, ContractSource
from .integrations.space_catalog import DEFAULT_SPACE_CATALOG, SpaceCatalog
from .models import (
    FEE_TYPE_SERVICE_FEE,
    PLAN_SOURCE_AD_HOC,
    PLAN_SOURCE_CONTRACT,
    Installment,
    OverageReceipt,
    Plan,
)
from .schemas import OverageConfirmedEvent

logger = logging.getLogger(__name__)

OutcomeStatus = Literal['created', 'duplicate', 'rejected']


@dataclass
class ConsumeOutcome:
    '''Result of consuming one overage event.'''

    status: OutcomeStatus
    event_id: str
    billing_month: str
    amount_cents: int = 0
    plan_id: str | None = None
    plan_source: str | None = None
    installment_id: str | None = None
    due_date: date | None = None
    duplicate_of: str | None = None
    alerts_emitted: int = 0
    message: str = ''
    detail: dict[str, Any] = field(default_factory=dict)


def payload_digest(event: OverageConfirmedEvent) -> str:
    '''Stable digest of the accepted payload, kept for redelivery forensics.'''
    canonical = json.dumps(event.model_dump(mode='json'), sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def next_due_date(billing_month: date, settings: Settings) -> date:
    '''Default due date: day BILLING_DUE_DAY of the month after billing_month.'''
    month_index = billing_month.year * 12 + (billing_month.month - 1) + settings.due_month_offset
    year, month_zero_based = divmod(month_index, 12)
    year_of_due = year
    month_of_due = month_zero_based + 1
    last_day = monthrange(year_of_due, month_of_due)[1]
    return date(year_of_due, month_of_due, min(settings.due_day, last_day))


def handle_event(
    payload: dict[str, Any],
    *,
    session_factory: Callable[[], Session],
    settings: Settings,
    contract_source: ContractSource | None = None,
    space_catalog: SpaceCatalog | None = None,
    max_attempts: int = 5,
) -> ConsumeOutcome:
    '''Validate, then consume one overage event inside a single transaction.'''
    try:
        event = OverageConfirmedEvent.model_validate(payload)
    except ValidationError as exc:
        errors = [
            {
                'loc': '.'.join(str(part) for part in error.get('loc', ())),
                'msg': error.get('msg', ''),
                'type': error.get('type', ''),
            }
            for error in exc.errors()
        ]
        return ConsumeOutcome(
            status='rejected',
            event_id=str(payload.get('event_id') or ''),
            billing_month=str(payload.get('billing_month') or ''),
            message='event rejected: payload does not match the overage contract',
            detail={'code': 'EVENT_SCHEMA_INVALID', 'errors': errors},
        )

    source = contract_source or DEFAULT_CONTRACT_SOURCE
    catalog = space_catalog or DEFAULT_SPACE_CATALOG

    items_total = event.items_total_cents
    if items_total != event.total_amount_cents:
        return _reject_mismatch(event, items_total=items_total, session_factory=session_factory, settings=settings)

    for attempt in range(1, max_attempts + 1):
        session = session_factory()
        try:
            outcome = _consume_once(
                session, event, settings=settings, contract_source=source, space_catalog=catalog
            )
            session.commit()
            return outcome
        except IntegrityError:
            session.rollback()
            existing = _load_receipt(session, event)
            if existing is not None:
                return _duplicate_outcome(session, event, existing)
            raise
        except OperationalError:
            session.rollback()
            if attempt == max_attempts:
                raise
            logger.warning('transient database error, retrying overage ingest attempt=%s', attempt)
            time.sleep(0.05 * attempt)
        finally:
            session.close()
    raise RuntimeError('unreachable retry state')


def _reject_mismatch(
    event: OverageConfirmedEvent,
    *,
    items_total: int,
    session_factory: Callable[[], Session],
    settings: Settings,
) -> ConsumeOutcome:
    '''Reject the event and emit exactly one alert (row + WARNING log line).'''
    message = (
        'overage amount mismatch: items_total_cents=%d total_amount_cents=%d'
        % (items_total, event.total_amount_cents)
    )
    detail = {
        'code': ALERT_OVERAGE_AMOUNT_MISMATCH,
        'items_total_cents': items_total,
        'total_amount_cents': event.total_amount_cents,
        'item_count': len(event.items),
    }
    session = session_factory()
    try:
        alert_id = emit_alert(
            session,
            org_id=event.org_id,
            event_id=event.event_id,
            billing_month=event.billing_month_date,
            code=ALERT_OVERAGE_AMOUNT_MISMATCH,
            message=message,
            detail=detail,
            settings=settings,
        )
        session.commit()
    finally:
        session.close()
    detail_with_alert = dict(detail, alert_id=str(alert_id))
    return ConsumeOutcome(
        status='rejected',
        event_id=event.event_id,
        billing_month=event.billing_month,
        amount_cents=event.total_amount_cents,
        alerts_emitted=1,
        message=message,
        detail=detail_with_alert,
    )


def _load_receipt(session: Session, event: OverageConfirmedEvent) -> OverageReceipt | None:
    stmt = select(OverageReceipt).where(
        or_(
            OverageReceipt.event_id == event.event_id,
            and_(
                OverageReceipt.org_id == event.org_id,
                OverageReceipt.billing_month == event.billing_month_date,
            ),
        )
    )
    return session.scalars(stmt).first()


def _duplicate_outcome(
    session: Session, event: OverageConfirmedEvent, receipt: OverageReceipt
) -> ConsumeOutcome:
    installment = session.get(Installment, receipt.installment_id) if receipt.installment_id else None
    plan = session.get(Plan, installment.plan_id) if installment is not None else None
    return ConsumeOutcome(
        status='duplicate',
        event_id=event.event_id,
        billing_month=event.billing_month,
        amount_cents=receipt.total_amount_cents,
        plan_id=str(plan.id) if plan is not None else None,
        plan_source=plan.source if plan is not None else None,
        installment_id=str(installment.id) if installment is not None else None,
        due_date=installment.due_date if installment is not None else None,
        duplicate_of=str(installment.id) if installment is not None else str(receipt.id),
        message='duplicate delivery ignored: this org already has a service fee for the month',
    )


def _build_item_details(
    session: Session, event: OverageConfirmedEvent, catalog: SpaceCatalog
) -> list[dict[str, Any]]:
    '''Project event items into item_details for invoice lines and contract tab.'''
    details: list[dict[str, Any]] = []
    for item in event.items:
        info = catalog.lookup(session, item.space_id)
        details.append(
            {
                'space_id': str(item.space_id),
                'space_name': item.space_name or (info.space_name if info else ''),
                'space_kind': item.space_kind or (info.space_kind if info else 'unknown'),
                'booking_id': item.booking_id,
                'session_start': item.session_start.isoformat(),
                'session_end': item.session_end.isoformat(),
                'billable_minutes': item.billable_minutes,
                'unit_price_cents': item.unit_price_cents,
                'amount_cents': item.amount_cents,
            }
        )
    return details


def _consume_once(
    session: Session,
    event: OverageConfirmedEvent,
    *,
    settings: Settings,
    contract_source: ContractSource,
    space_catalog: SpaceCatalog,
) -> ConsumeOutcome:
    '''Single attempt. Caller owns the transaction and the retry policy.'''
    billing_month = event.billing_month_date
    existing = _load_receipt(session, event)
    if existing is not None:
        outcome = _duplicate_outcome(session, event, existing)
        logger.info(
            'duplicate overage delivery ignored org_id=%s billing_month=%s event_id=%s',
            event.org_id,
            event.billing_month,
            event.event_id,
        )
        return outcome

    receipt = OverageReceipt(
        org_id=event.org_id,
        site_id=event.site_id,
        event_id=event.event_id,
        billing_month=billing_month,
        total_amount_cents=event.total_amount_cents,
        item_count=len(event.items),
        payload_digest=payload_digest(event),
        status='accepted',
        created_by=settings.actor,
    )
    session.add(receipt)
    session.flush()  # unique keys claim idempotency before any plan exists

    contract = contract_source.get_active_contract(
        session, event.org_id, as_of=event.occurred_at.date()
    )
    if contract is not None:
        plan = session.scalars(
            select(Plan).where(
                Plan.org_id == event.org_id,
                Plan.billing_month == billing_month,
                Plan.source == PLAN_SOURCE_CONTRACT,
                Plan.contract_id == contract.id,
                Plan.deleted_at.is_(None),
            )
        ).first()
        if plan is None:
            plan = Plan(
                org_id=event.org_id,
                site_id=event.site_id,
                source=PLAN_SOURCE_CONTRACT,
                contract_id=contract.id,
                contract_no=contract.contract_no,
                billing_month=billing_month,
                currency=event.currency,
                total_amount_cents=0,
                status='open',
                created_by=settings.actor,
            )
            session.add(plan)
            session.flush()
    else:
        plan = session.scalars(
            select(Plan).where(
                Plan.org_id == event.org_id,
                Plan.billing_month == billing_month,
                Plan.source == PLAN_SOURCE_AD_HOC,
                Plan.deleted_at.is_(None),
            )
        ).first()
        if plan is None:
            plan = Plan(
                org_id=event.org_id,
                site_id=event.site_id,
                source=PLAN_SOURCE_AD_HOC,
                contract_id=None,
                contract_no=None,
                billing_month=billing_month,
                currency=event.currency,
                total_amount_cents=0,
                status='open',
                created_by=settings.actor,
            )
            session.add(plan)
            session.flush()

    item_details = _build_item_details(session, event, space_catalog)
    due_date = next_due_date(billing_month, settings)
    installment = Installment(
        org_id=event.org_id,
        site_id=event.site_id,
        plan_id=plan.id,
        fee_type=FEE_TYPE_SERVICE_FEE,
        billing_month=billing_month,
        due_date=due_date,
        amount_cents=event.total_amount_cents,
        currency=event.currency,
        status='open',
        item_count=len(item_details),
        item_details=item_details,
        source_event_id=event.event_id,
        created_by=settings.actor,
    )
    session.add(installment)
    session.flush()

    plan.total_amount_cents = plan.total_amount_cents + installment.amount_cents
    receipt.installment_id = installment.id
    session.flush()

    logger.info(
        'service fee installment created installment_id=%s org_id=%s billing_month=%s amount_cents=%s plan_source=%s',
        installment.id,
        event.org_id,
        event.billing_month,
        installment.amount_cents,
        plan.source,
    )
    return ConsumeOutcome(
        status='created',
        event_id=event.event_id,
        billing_month=event.billing_month,
        amount_cents=installment.amount_cents,
        plan_id=str(plan.id),
        plan_source=plan.source,
        installment_id=str(installment.id),
        due_date=due_date,
        message='service fee installment created',
    )