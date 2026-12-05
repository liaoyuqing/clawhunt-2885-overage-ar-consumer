'''Alert emission: one durable row, one structured WARNING line, optional JSONL sink.'''
from __future__ import annotations

import json
import logging
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from .config import Settings
from .models import AlertLog

ALERT_LOGGER_NAME = 'billing.alerts'
ALERT_OVERAGE_AMOUNT_MISMATCH = 'OVERAGE_AMOUNT_MISMATCH'

alert_logger = logging.getLogger(ALERT_LOGGER_NAME)


def emit_alert(
    session: Session,
    *,
    org_id: uuid.UUID,
    event_id: str | None,
    billing_month: date | None,
    code: str,
    message: str,
    detail: dict[str, Any],
    settings: Settings,
) -> uuid.UUID:
    '''Persist one alert row and mirror it to the log stream and JSONL sink.'''
    alert = AlertLog(
        org_id=org_id,
        event_id=event_id,
        billing_month=billing_month,
        alert_code=code,
        severity='warning',
        message=message,
        detail=detail,
        created_by=settings.actor,
    )
    session.add(alert)
    session.flush()
    payload: dict[str, Any] = {
        'alert_id': str(alert.id),
        'alert_code': code,
        'severity': 'warning',
        'org_id': str(org_id),
        'event_id': event_id,
        'billing_month': billing_month.isoformat() if billing_month else None,
        'message': message,
        'detail': detail,
    }
    alert_logger.warning(message, extra={'alert': payload})
    if settings.alert_log_path:
        path = Path(settings.alert_log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + chr(10))
    return alert.id
