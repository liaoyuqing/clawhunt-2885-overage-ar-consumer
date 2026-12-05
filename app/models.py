'''SQLAlchemy 2 ORM models for the overage service-fee receivable module.'''
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON, Uuid

PLAN_SOURCE_CONTRACT = 'contract'
PLAN_SOURCE_AD_HOC = 'ad_hoc'
FEE_TYPE_SERVICE_FEE = 'service_fee'
DEFAULT_ACTOR = 'system:overage-consumer'


def utcnow() -> datetime:
    '''Timezone-aware UTC timestamp used for every business column.'''
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    '''Declarative base shared by the app and Alembic.'''


class TimestampMixin:
    '''Platform-wide business columns: UUID id, org/site scope, audit and soft delete.'''

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default=DEFAULT_ACTOR)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Plan(TimestampMixin, Base):
    '''Receivable plan a service fee is attached to (contract plan or ad-hoc plan).'''

    __tablename__ = 'plans'

    source: Mapped[str] = mapped_column(String(16), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    contract_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    billing_month: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default='CNY')
    total_amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default='open')

    __table_args__ = (
        CheckConstraint(
            'total_amount_cents >= 0',
            name='ck_plans_total_amount_non_negative',
        ),
        CheckConstraint(
            "source <> 'contract' OR contract_id IS NOT NULL",
            name='ck_plans_contract_requires_id',
        ),
        Index(
            'uq_plans_contract_month',
            'org_id',
            'billing_month',
            'contract_id',
            unique=True,
            sqlite_where=text("source = 'contract' AND deleted_at IS NULL"),
            postgresql_where=text("source = 'contract' AND deleted_at IS NULL"),
        ),
        Index(
            'uq_plans_ad_hoc_month',
            'org_id',
            'billing_month',
            unique=True,
            sqlite_where=text("source = 'ad_hoc' AND deleted_at IS NULL"),
            postgresql_where=text("source = 'ad_hoc' AND deleted_at IS NULL"),
        ),
    )


class Installment(TimestampMixin, Base):
    '''A single receivable installment; service fees are split per billing month.'''

    __tablename__ = 'installments'

    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey('plans.id', ondelete='RESTRICT'), nullable=False, index=True
    )
    fee_type: Mapped[str] = mapped_column(String(24), nullable=False, default=FEE_TYPE_SERVICE_FEE)
    billing_month: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default='CNY')
    status: Mapped[str] = mapped_column(String(16), nullable=False, default='open')
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    item_details: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB(), 'postgresql'), nullable=False, default=list
    )
    source_event_id: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        CheckConstraint('amount_cents >= 0', name='ck_installments_amount_non_negative'),
        Index(
            'uq_installments_service_fee_month',
            'org_id',
            'billing_month',
            unique=True,
            sqlite_where=text("fee_type = 'service_fee' AND deleted_at IS NULL"),
            postgresql_where=text("fee_type = 'service_fee' AND deleted_at IS NULL"),
        ),
    )


class OverageReceipt(TimestampMixin, Base):
    '''Idempotency ledger: one accepted overage event per org and billing month.'''

    __tablename__ = 'overage_receipts'

    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    billing_month: Mapped[date] = mapped_column(Date, nullable=False)
    total_amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    item_count: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    installment_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default='accepted')

    __table_args__ = (
        UniqueConstraint('event_id', name='uq_overage_receipts_event_id'),
        UniqueConstraint('org_id', 'billing_month', name='uq_overage_receipts_org_month'),
        CheckConstraint('total_amount_cents >= 0', name='ck_receipts_total_non_negative'),
    )


class AlertLog(TimestampMixin, Base):
    '''Durable alert row: one row per rejected or suspicious event.'''

    __tablename__ = 'alert_logs'

    event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    billing_month: Mapped[date | None] = mapped_column(Date, nullable=True)
    alert_code: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default='warning')
    message: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), 'postgresql'), nullable=False, default=dict
    )


class ContractRef(TimestampMixin, Base):
    '''Local stub of the contract system: active contract lookup for one org.'''

    __tablename__ = 'contract_refs'

    contract_no: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default='active')
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    plan_code: Mapped[str] = mapped_column(String(32), nullable=False, default='standard')

    __table_args__ = (
        UniqueConstraint('org_id', 'contract_no', name='uq_contract_refs_org_contract_no'),
    )


class SpaceRef(TimestampMixin, Base):
    '''Local stub of S2-SPACE: space id to display metadata.'''

    __tablename__ = 'space_refs'

    space_name: Mapped[str] = mapped_column(String(64), nullable=False)
    space_kind: Mapped[str] = mapped_column(String(24), nullable=False, default='meeting_room')
