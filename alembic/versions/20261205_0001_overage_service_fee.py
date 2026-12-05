'''overage service fee receivable: plans, installments, receipts, alerts, stubs'''
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261205_0001'
down_revision = None
branch_labels = None
depends_on = None

CONTRACT_PLAN_PREDICATE = sa.text("source = 'contract' AND deleted_at IS NULL")
AD_HOC_PLAN_PREDICATE = sa.text("source = 'ad_hoc' AND deleted_at IS NULL")
SERVICE_FEE_PREDICATE = sa.text("fee_type = 'service_fee' AND deleted_at IS NULL")


def _json_column() -> sa.types.TypeEngine:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')


def upgrade() -> None:
    op.create_table(
        'plans',
        sa.Column('id', sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column('org_id', sa.Uuid(as_uuid=True), nullable=False),
        sa.Column('site_id', sa.Uuid(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=64), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('source', sa.String(length=16), nullable=False),
        sa.Column('contract_id', sa.Uuid(as_uuid=True), nullable=True),
        sa.Column('contract_no', sa.String(length=64), nullable=True),
        sa.Column('billing_month', sa.Date(), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('total_amount_cents', sa.BigInteger(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.CheckConstraint('total_amount_cents >= 0', name='ck_plans_total_amount_non_negative'),
        sa.CheckConstraint(
            "source <> 'contract' OR contract_id IS NOT NULL",
            name='ck_plans_contract_requires_id',
        ),
    )
    op.create_index('ix_plans_org_id', 'plans', ['org_id'])
    op.create_index('ix_plans_site_id', 'plans', ['site_id'])
    op.create_index('ix_plans_billing_month', 'plans', ['billing_month'])
    op.create_index(
        'uq_plans_contract_month',
        'plans',
        ['org_id', 'billing_month', 'contract_id'],
        unique=True,
        sqlite_where=CONTRACT_PLAN_PREDICATE,
        postgresql_where=CONTRACT_PLAN_PREDICATE,
    )
    op.create_index(
        'uq_plans_ad_hoc_month',
        'plans',
        ['org_id', 'billing_month'],
        unique=True,
        sqlite_where=AD_HOC_PLAN_PREDICATE,
        postgresql_where=AD_HOC_PLAN_PREDICATE,
    )

    op.create_table(
        'contract_refs',
        sa.Column('id', sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column('org_id', sa.Uuid(as_uuid=True), nullable=False),
        sa.Column('site_id', sa.Uuid(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=64), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('contract_no', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('effective_from', sa.Date(), nullable=False),
        sa.Column('effective_to', sa.Date(), nullable=True),
        sa.Column('plan_code', sa.String(length=32), nullable=False),
        sa.UniqueConstraint('org_id', 'contract_no', name='uq_contract_refs_org_contract_no'),
    )
    op.create_index('ix_contract_refs_org_id', 'contract_refs', ['org_id'])
    op.create_index('ix_contract_refs_site_id', 'contract_refs', ['site_id'])

    op.create_table(
        'space_refs',
        sa.Column('id', sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column('org_id', sa.Uuid(as_uuid=True), nullable=False),
        sa.Column('site_id', sa.Uuid(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=64), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('space_name', sa.String(length=64), nullable=False),
        sa.Column('space_kind', sa.String(length=24), nullable=False),
    )
    op.create_index('ix_space_refs_org_id', 'space_refs', ['org_id'])
    op.create_index('ix_space_refs_site_id', 'space_refs', ['site_id'])

    op.create_table(
        'overage_receipts',
        sa.Column('id', sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column('org_id', sa.Uuid(as_uuid=True), nullable=False),
        sa.Column('site_id', sa.Uuid(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=64), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('event_id', sa.String(length=64), nullable=False),
        sa.Column('billing_month', sa.Date(), nullable=False),
        sa.Column('total_amount_cents', sa.BigInteger(), nullable=False),
        sa.Column('item_count', sa.Integer(), nullable=False),
        sa.Column('payload_digest', sa.String(length=64), nullable=False),
        sa.Column('installment_id', sa.Uuid(as_uuid=True), nullable=True),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.CheckConstraint('total_amount_cents >= 0', name='ck_receipts_total_non_negative'),
        sa.UniqueConstraint('event_id', name='uq_overage_receipts_event_id'),
        sa.UniqueConstraint('org_id', 'billing_month', name='uq_overage_receipts_org_month'),
    )
    op.create_index('ix_overage_receipts_org_id', 'overage_receipts', ['org_id'])
    op.create_index('ix_overage_receipts_site_id', 'overage_receipts', ['site_id'])

    op.create_table(
        'alert_logs',
        sa.Column('id', sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column('org_id', sa.Uuid(as_uuid=True), nullable=False),
        sa.Column('site_id', sa.Uuid(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=64), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('event_id', sa.String(length=64), nullable=True),
        sa.Column('billing_month', sa.Date(), nullable=True),
        sa.Column('alert_code', sa.String(length=48), nullable=False),
        sa.Column('severity', sa.String(length=16), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('detail', _json_column(), nullable=False),
    )
    op.create_index('ix_alert_logs_org_id', 'alert_logs', ['org_id'])
    op.create_index('ix_alert_logs_site_id', 'alert_logs', ['site_id'])

    op.create_table(
        'installments',
        sa.Column('id', sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column('org_id', sa.Uuid(as_uuid=True), nullable=False),
        sa.Column('site_id', sa.Uuid(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=64), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('plan_id', sa.Uuid(as_uuid=True), nullable=False),
        sa.Column('fee_type', sa.String(length=24), nullable=False),
        sa.Column('billing_month', sa.Date(), nullable=False),
        sa.Column('due_date', sa.Date(), nullable=False),
        sa.Column('amount_cents', sa.BigInteger(), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('item_count', sa.Integer(), nullable=False),
        sa.Column('item_details', _json_column(), nullable=False),
        sa.Column('source_event_id', sa.String(length=64), nullable=False),
        sa.CheckConstraint('amount_cents >= 0', name='ck_installments_amount_non_negative'),
        sa.ForeignKeyConstraint(['plan_id'], ['plans.id'], name='fk_installments_plan_id', ondelete='RESTRICT'),
    )
    op.create_index('ix_installments_org_id', 'installments', ['org_id'])
    op.create_index('ix_installments_site_id', 'installments', ['site_id'])
    op.create_index('ix_installments_plan_id', 'installments', ['plan_id'])
    op.create_index('ix_installments_billing_month', 'installments', ['billing_month'])
    op.create_index(
        'uq_installments_service_fee_month',
        'installments',
        ['org_id', 'billing_month'],
        unique=True,
        sqlite_where=SERVICE_FEE_PREDICATE,
        postgresql_where=SERVICE_FEE_PREDICATE,
    )


def downgrade() -> None:
    op.drop_index('uq_installments_service_fee_month', table_name='installments')
    op.drop_index('ix_installments_billing_month', table_name='installments')
    op.drop_index('ix_installments_plan_id', table_name='installments')
    op.drop_index('ix_installments_site_id', table_name='installments')
    op.drop_index('ix_installments_org_id', table_name='installments')
    op.drop_table('installments')
    op.drop_index('ix_alert_logs_site_id', table_name='alert_logs')
    op.drop_index('ix_alert_logs_org_id', table_name='alert_logs')
    op.drop_table('alert_logs')
    op.drop_index('ix_overage_receipts_site_id', table_name='overage_receipts')
    op.drop_index('ix_overage_receipts_org_id', table_name='overage_receipts')
    op.drop_table('overage_receipts')
    op.drop_index('ix_space_refs_site_id', table_name='space_refs')
    op.drop_index('ix_space_refs_org_id', table_name='space_refs')
    op.drop_table('space_refs')
    op.drop_index('ix_contract_refs_site_id', table_name='contract_refs')
    op.drop_index('ix_contract_refs_org_id', table_name='contract_refs')
    op.drop_table('contract_refs')
    op.drop_index('uq_plans_ad_hoc_month', table_name='plans')
    op.drop_index('uq_plans_contract_month', table_name='plans')
    op.drop_index('ix_plans_billing_month', table_name='plans')
    op.drop_index('ix_plans_site_id', table_name='plans')
    op.drop_index('ix_plans_org_id', table_name='plans')
    op.drop_table('plans')
