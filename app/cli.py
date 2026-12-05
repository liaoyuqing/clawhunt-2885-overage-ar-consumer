'''CLI entry: python -m app.cli --file events/overage_confirmed.sample.json.'''
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from typing import Sequence

from .config import ConfigError, load_settings
from .consumer import handle_event
from .db import get_session_factory


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m app.cli',
        description='Consume one booking.overage_confirmed event JSON file.',
    )
    parser.add_argument('--file', required=True, help='path to an event JSON document')
    parser.add_argument('--database-url', default=None, help='override DATABASE_URL for this run')
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
    except ConfigError as exc:
        print('config error: ' + str(exc), file=sys.stderr)
        return 2
    if args.database_url:
        settings = replace(settings, database_url=args.database_url)
    with open(args.file, encoding='utf-8') as handle:
        payload = json.load(handle)
    outcome = handle_event(
        payload,
        session_factory=get_session_factory(settings.database_url),
        settings=settings,
    )
    body = {
        'status': outcome.status,
        'event_id': outcome.event_id,
        'billing_month': outcome.billing_month,
        'amount_cents': outcome.amount_cents,
        'plan_id': outcome.plan_id,
        'plan_source': outcome.plan_source,
        'installment_id': outcome.installment_id,
        'due_date': outcome.due_date.isoformat() if outcome.due_date else None,
        'alerts_emitted': outcome.alerts_emitted,
        'duplicate_of': outcome.duplicate_of,
        'message': outcome.message,
        'detail': outcome.detail,
    }
    print(json.dumps(body, ensure_ascii=False, sort_keys=True))
    return 0 if outcome.status in ('created', 'duplicate') else 2


if __name__ == '__main__':
    raise SystemExit(main())
