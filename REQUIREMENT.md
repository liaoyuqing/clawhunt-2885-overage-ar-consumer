# Task brief: shared space overage service fee to receivable (S4-FIN-017)

This repository is the reference implementation of one delivery task. The text below restates the
upstream brief in a readable form; the authoritative acceptance criteria are the four items in
section 3.

## 1. Background

The customer operates a member space platform. Meeting rooms, negotiation rooms, multi-function halls
and recording rooms are booked per session; member rights are deducted automatically, and usage beyond
the entitlement produces a service fee. The booking side calculates that fee with its own rules and
confirms it once per month.

This task covers only the last mile: turn a confirmed overage bill into a receivable. It never
recalculates money.

## 2. Scope

Consume the `booking.overage_confirmed` event (organization, billing month, item lines with space,
session, billable minutes, unit price in cents and amount in cents) and create one
`fee_type = service_fee` installment, attached to the plan of the organization's currently effective
contract. When no contract is effective, create an independent `source = ad_hoc` plan for the month.

* Due date defaults to the 10th of the following month and is configurable.
* Item lines are stored in `item_details` for invoice lines and for the contract tab.
* The same organization and billing month produces exactly one installment.
* The module only checks that the item amounts add up to the confirmed total. A mismatch rejects the
  event and raises one alert.

## 3. Acceptance criteria

1. An event with three item lines creates one service fee installment whose amount equals the item sum.
2. Delivering the same organization and month again does not create a second installment.
3. An organization without an effective contract gets an independent `source = ad_hoc` plan.
4. An event whose item sum differs from the total is rejected and produces exactly one alert record.

## 4. Technical constraints

* Python 3.11, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16; Redis is available but not required here.
* Business tables carry `id` (UUID), `org_id`, `site_id`, `created_at`, `created_by`, `updated_at` and
  `deleted_at` for soft deletion.
* Money is stored as an integer number of cents.
* Configuration and credentials come from environment variables only.
* No third-party SDK that ships data outside the deployment.
* Interfaces owned by other tasks are mocked or represented by local tables, and the seams are
  documented in the README.

## 5. Deliverables

Event consumer with an explicit entry point, event samples and a JSON Schema, data model and alembic
migration with a unique key that survives concurrent duplicate deliveries, a pytest suite that runs on
SQLite by default, a README with event format and integration points, and the raw evidence logs under
`docs/checks/`.
