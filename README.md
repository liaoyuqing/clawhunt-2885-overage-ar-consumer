# Overage service fee to receivable consumer (S4-FIN-017)

Consumes the `booking.overage_confirmed` event published by the space booking side and books one
`fee_type = service_fee` installment per organization and billing month. The module never recalculates
money: it only checks that the item lines add up to the announced total, then stores the confirmed lines
as `item_details` so that invoicing and the contract tab can render them later.

## 1. What the consumer does

1. Validate the payload against `events/overage_confirmed.schema.json` (JSON Schema 2020-12) and the
   Pydantic model in `app/schemas.py`.
2. Compare `sum(items[].amount_cents)` with `total_amount_cents`. A mismatch rejects the event with
   HTTP 422 (or exit code 2 on the CLI), writes exactly one alert row to `alert_logs`, emits one
   `WARNING` on the `billing.alerts` logger and appends one JSON line to the optional alert sink file.
3. Resolve the organization's currently effective contract from `contract_refs`. With a contract, the
   installment hangs under the `source = contract` plan of that month; without one, an independent
   `source = ad_hoc` plan is created for the month.
4. Insert the `overage_receipts` claim row first, so the database unique keys decide the winner when the
   same organization and month arrive twice, even in parallel.
5. Create the installment with `due_date` = the configured day of the following month (default: the 10th)
   and add its amount to the plan total.

## 2. Event format

`events/overage_confirmed.sample.json` is a three-line event (24000 + 12000 + 20000 = 56000 cents).
`events/overage_confirmed.mismatch.sample.json` is the same event with an inconsistent total and
`events/overage_confirmed.ad_hoc.sample.json` belongs to an organization without a contract.

| Field | Type | Meaning |
| --- | --- | --- |
| `event_id` | string, 8-64 chars | Producer event id, unique per delivery attempt. |
| `event_type` | const `booking.overage_confirmed` | Only this event is accepted. |
| `version` | const `1` | Schema version. |
| `occurred_at` | RFC 3339 date-time | When the booking side confirmed the bill. |
| `org_id` | uuid | Organization that owns the spaces. |
| `site_id` | uuid | Site the overage belongs to. |
| `billing_month` | `YYYY-MM` | Month the overage is billed for. |
| `currency` | `CNY` | Only CNY is supported today. |
| `total_amount_cents` | integer >= 0 | Confirmed total in cents; must equal the item sum. |
| `items[]` | array, 1-200 | One entry per space and session. |
| `items[].space_id` | uuid | Space id from the S2-SPACE stub. |
| `items[].space_name` | string, 1-64 | Snapshot of the space name at confirmation time. |
| `items[].space_kind` | string or null, <= 24 | Optional space type, e.g. `meeting_room`. |
| `items[].booking_id` | string, 1-64 | Booking reference kept for traceability. |
| `items[].session_start` / `session_end` | date-time | Session window; end must be after start. |
| `items[].billable_minutes` | integer, 1-10080 | Minutes charged for that session. |
| `items[].unit_price_cents` | integer >= 0 | Price per hour in cents, kept as received. |
| `items[].amount_cents` | integer >= 0 | Line amount in cents. |
| `confirmed_by` | string, 1-64 | Operator or service that confirmed the bill. |
| `source` | string, default `S2-SPACE` | Producing system; used for tracing only. |

Money is always an integer number of cents; floats are rejected by both the schema and the model.
Unknown fields are rejected (`additionalProperties: false`, `extra = forbid`).

## 3. Delivery entries

HTTP service (FastAPI):

```
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
POST /api/v1/events/booking.overage-confirmed
```

* `201` created, body `{"status": "created", ...}`.
* `200` duplicate, body carries `duplicate_of` pointing at the existing installment.
* `422` rejected (amount mismatch or schema failure); the mismatch body contains
  `detail.code = OVERAGE_AMOUNT_MISMATCH`, `items_total_cents` and `total_amount_cents`.
* `GET /healthz` returns the service name and version.

Command line consumer, useful for replays and for one-shot batch jobs:

```
python -m app.cli --file events/overage_confirmed.sample.json
```

The CLI prints the same outcome as JSON and exits with `0` for created or duplicate and `2` for a
rejected event or a configuration error.

## 4. Configuration

All settings come from environment variables; nothing is read from files or hard-coded.

| Variable | Default | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite+pysqlite:///./billing_local.db` | SQLAlchemy URL; PostgreSQL 16 in production. |
| `BILLING_DUE_DAY` | `10` | Day of month the installment falls due, 1-28. |
| `BILLING_DUE_MONTH_OFFSET` | `1` | Months added to the billing month before applying the due day. |
| `ALERT_LOG_PATH` | empty | When set, alerts are also appended to this file as JSON lines. |
| `BILLING_ACTOR` | `system:overage-consumer` | Value written to `created_by` / `updated_by`. |

`BILLING_DUE_DAY=10` with `BILLING_DUE_MONTH_OFFSET=1` maps `2026-11` to `2026-12-10`; the tests also
prove the override path (`BILLING_DUE_DAY=15`, offset `2` yields `2027-01-15` for the same month).

## 5. Data model and idempotency keys

| Table | Purpose |
| --- | --- |
| `plans` | Receivable plan per organization, month and contract, or one `ad_hoc` plan per month. |
| `installments` | The service fee installment, `item_details` JSON, `due_date`, `status`. |
| `overage_receipts` | Acceptance claim for one organization and month, keeps the payload digest. |
| `alert_logs` | One row per rejected event, with code, severity and detail JSON. |
| `contract_refs` | Local projection of the contract service used to resolve the effective contract. |
| `space_refs` | Local projection of the S2-SPACE stub, keyed by the space id itself. |

Every business table carries `id` (UUID), `org_id`, `site_id`, `created_at`, `created_by`, `updated_at`
and `deleted_at` for soft deletion.

Idempotency is enforced by the database, not by application checks alone:

* `uq_installments_service_fee_month` on `(org_id, billing_month)` where
  `fee_type = 'service_fee' AND deleted_at IS NULL`.
* `uq_overage_receipts_org_month` on `(org_id, billing_month)` and `uq_overage_receipts_event_id` on
  `event_id`.
* `uq_plans_contract_month` on `(org_id, billing_month, contract_id)` and `uq_plans_ad_hoc_month` on
  `(org_id, billing_month)`, both limited to live rows.

Two simultaneous deliveries therefore race on the same unique key: the first transaction commits, the
second one gets an integrity error, rolls back, reloads the receipt and answers `duplicate`. The
concurrency test starts both requests at a barrier and asserts one created plus one duplicate, and
exactly one installment, one receipt and one plan row.

## 6. Integration points

* **S2-SPACE**: not called at runtime. `space_refs` is the local stub; a row id is the space id from the
  event, and `scripts/seed_stub_data.py` fills the demo spaces used by the samples.
* **Contract / plan source**: `app/integrations/contract_source.py` defines a `ContractSource` port and a
  table-backed implementation reading `contract_refs` with `status = active`, `effective_from <= as_of`
  and `effective_to` empty or not in the past. Point the port at the real contract service later without
  touching the consumer.
* **Alert destination**: `alert_logs` table is the source of truth; the same payload goes to the
  `billing.alerts` logger and, when configured, to `ALERT_LOG_PATH` as JSON lines so that a log shipper
  can pick it up.
* **Invoice / contract tab**: both read `installments.item_details`; every line keeps space, session,
  minutes, unit price and amount, so no downstream recalculation is needed.

## 7. Run and test

From the repository root:

```
python -m pip install -r requirements-dev.txt
python -m pytest
```

Tests default to a file SQLite database created per test in a temporary directory, so a plain `pytest`
needs no PostgreSQL. For a PostgreSQL run, export `DATABASE_URL` and create the schema first:

```
python -m alembic upgrade head
python -m pytest
```

The suite has 21 cases covering the four acceptance criteria, the concurrency race, the JSON Schema,
the CLI and the migration.

A deterministic offline self-check needs no pytest and no external database; it drives the four
acceptance behaviours through the real `handle_event` entry point on a throwaway SQLite database and
prints one line per check:

```
python scripts/selfcheck.py
```

```
python -m pytest -v
```

## 8. Evidence

`docs/checks/` holds the raw output of the runs used in the delivery note:

* `pytest.log` - 42 lines, ends with `21 passed, 1 warning` and `# exit code: 0`.
* `ac-evidence.log` - 173 lines, one block per acceptance criterion with test name, line number and the
  asserted expressions; last line `summary: cases=21 asserts=127 passed=21 failed=0`.
* `migration.log` - 56 lines of real `alembic upgrade head`, `current`, `check`, `downgrade base` and a
  second `upgrade head`, including the `sqlite_master` dump of the partial unique indexes.
* `selfcheck-output.log` - 5 lines, the offline self-check result for AC1, AC2, AC3 and AC4.

Regenerate them from the repository root:

```
python scripts/run_pytest_log.py
python scripts/build_ac_evidence.py
python scripts/run_migration_log.py
python scripts/selfcheck.py
```

## 9. PostgreSQL notes

* `item_details` uses `JSONB` on PostgreSQL and `JSON` on SQLite.
* Partial unique indexes are emitted with `postgresql_where` as well as `sqlite_where`, so the same
  alembic revision protects both backends.
* The consumer retries `OperationalError` a few times with backoff, which covers transient lock and
  serialization failures under load.
* Timestamps are timezone aware; amounts stay `BIGINT` cents.

## 10. Repository layout

```
app/            consumer, FastAPI app, CLI, models, schemas, settings, integrations
alembic/        migration environment and the single revision
events/         JSON Schema plus three sample events
tests/          pytest suite (acceptance, concurrency, contract, migration)
scripts/        evidence generators and the demo seed
docs/checks/    pytest, AC and migration evidence logs
```
