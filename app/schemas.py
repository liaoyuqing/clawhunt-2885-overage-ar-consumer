'''Pydantic contract for the booking.overage_confirmed event.'''
from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictInt, model_validator

EVENT_TYPE = 'booking.overage_confirmed'
BILLING_MONTH_PATTERN = r'^[0-9]{4}-(0[1-9]|1[0-2])$'


class OverageItem(BaseModel):
    '''One billable space session inside a monthly overage bill.'''

    model_config = ConfigDict(extra='forbid')

    space_id: uuid.UUID
    space_name: str = Field(min_length=1, max_length=64)
    space_kind: str | None = Field(default=None, max_length=24)
    booking_id: str = Field(min_length=1, max_length=64)
    session_start: AwareDatetime
    session_end: AwareDatetime
    billable_minutes: StrictInt = Field(ge=1, le=10080)
    unit_price_cents: StrictInt = Field(ge=0)
    amount_cents: StrictInt = Field(ge=0)

    @model_validator(mode='after')
    def _session_must_end_after_start(self) -> OverageItem:
        if self.session_end <= self.session_start:
            raise ValueError('session_end must be later than session_start')
        return self


class OverageConfirmedEvent(BaseModel):
    '''Confirmed monthly overage bill published by the space booking side.'''

    model_config = ConfigDict(extra='forbid')

    event_id: str = Field(min_length=8, max_length=64)
    event_type: Literal['booking.overage_confirmed'] = EVENT_TYPE
    version: Literal[1] = 1
    occurred_at: AwareDatetime
    org_id: uuid.UUID
    site_id: uuid.UUID
    billing_month: str = Field(pattern=BILLING_MONTH_PATTERN)
    currency: Literal['CNY'] = 'CNY'
    total_amount_cents: StrictInt = Field(ge=0)
    items: list[OverageItem] = Field(min_length=1, max_length=200)
    confirmed_by: str = Field(min_length=1, max_length=64)
    source: str = Field(default='S2-SPACE', min_length=1, max_length=32)

    @property
    def billing_month_date(self) -> date:
        year_text, month_text = self.billing_month.split('-')
        return date(int(year_text), int(month_text), 1)

    @property
    def items_total_cents(self) -> int:
        return sum(item.amount_cents for item in self.items)


class IngestResponse(BaseModel):
    '''Stable response body for both the HTTP endpoint and the CLI consumer.'''

    status: Literal['created', 'duplicate']
    event_id: str
    billing_month: str
    amount_cents: int
    plan_id: str | None = None
    plan_source: str | None = None
    installment_id: str | None = None
    due_date: date | None = None
    duplicate_of: str | None = None
    message: str = ''
