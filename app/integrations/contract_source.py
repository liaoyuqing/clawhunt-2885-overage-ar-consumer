'''Contract lookup seam. Production swaps in the CRM contract API client.'''
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ContractRef


@dataclass(frozen=True)
class ActiveContract:
    '''Minimal contract projection needed to pick a receivable plan.'''

    id: uuid.UUID
    contract_no: str
    plan_code: str


class ContractSource:
    '''Port: the contract that is effective for an org at a given date.'''

    def get_active_contract(
        self, session: Session, org_id: uuid.UUID, as_of: date
    ) -> ActiveContract | None:
        raise NotImplementedError


class TableContractSource(ContractSource):
    '''Stub backed by the local contract_refs table (no external call).'''

    def get_active_contract(
        self, session: Session, org_id: uuid.UUID, as_of: date
    ) -> ActiveContract | None:
        stmt = (
            select(ContractRef)
            .where(
                ContractRef.org_id == org_id,
                ContractRef.status == 'active',
                ContractRef.deleted_at.is_(None),
                ContractRef.effective_from <= as_of,
            )
            .order_by(ContractRef.effective_from.desc())
        )
        for row in session.scalars(stmt):
            if row.effective_to is None or row.effective_to >= as_of:
                return ActiveContract(id=row.id, contract_no=row.contract_no, plan_code=row.plan_code)
        return None


DEFAULT_CONTRACT_SOURCE = TableContractSource()
