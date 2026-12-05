'''Runtime configuration. Every setting comes from an environment variable.'''
from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_DATABASE_URL = 'sqlite+pysqlite:///./billing_local.db'
DEFAULT_ACTOR = 'system:overage-consumer'


class ConfigError(RuntimeError):
    '''Raised when an environment variable holds an unusable value.'''


def _read_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == '':
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ConfigError(name + ' must be an integer, got: ' + raw) from exc
    if value < minimum or value > maximum:
        raise ConfigError('%s must be between %d and %d' % (name, minimum, maximum))
    return value


@dataclass(frozen=True)
class Settings:
    '''Immutable settings snapshot for one consumer run.'''

    database_url: str
    due_day: int
    due_month_offset: int
    alert_log_path: str | None
    actor: str


def load_settings() -> Settings:
    '''Read settings from the process environment on every call.'''
    return Settings(
        database_url=os.environ.get('DATABASE_URL', DEFAULT_DATABASE_URL).strip(),
        due_day=_read_int('BILLING_DUE_DAY', 10, minimum=1, maximum=28),
        due_month_offset=_read_int('BILLING_DUE_MONTH_OFFSET', 1, minimum=0, maximum=3),
        alert_log_path=(os.environ.get('ALERT_LOG_PATH') or '').strip() or None,
        actor=(os.environ.get('BILLING_ACTOR') or '').strip() or DEFAULT_ACTOR,
    )
