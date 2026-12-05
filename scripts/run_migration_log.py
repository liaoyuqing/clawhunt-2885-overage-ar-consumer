'''Run the real alembic CLI on a throwaway database and log it to docs/checks/migration.log.'''
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / 'docs' / 'checks' / 'migration.log'
WORKDIR = ROOT / 'artifacts' / 'migration_check'


def main() -> int:
    WORKDIR.mkdir(parents=True, exist_ok=True)
    db_path = WORKDIR / 'migration_check.db'
    if db_path.exists():
        db_path.unlink()
    url = 'sqlite+pysqlite:///' + db_path.as_posix()
    os.environ['DATABASE_URL'] = url

    lines: list[str] = [
        '# migration evidence for S4-FIN-017 (alembic, sqlite throwaway database)',
        '# database file: artifacts/migration_check/migration_check.db (deleted after the run)',
        '# all commands below are real CLI invocations; output is verbatim',
        '',
    ]
    failures = 0

    def run(args: list[str]) -> None:
        nonlocal failures
        printable = 'python -m alembic ' + ' '.join(args)
        lines.append('$ ' + printable)
        proc = subprocess.run(
            [sys.executable, '-m', 'alembic'] + args,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
        )
        output = (proc.stdout + proc.stderr).strip()
        lines.extend(output.splitlines() if output else ['(no output)'])
        lines.append('exit=%d' % proc.returncode)
        lines.append('')
        if proc.returncode != 0:
            failures += 1

    def inspect(label: str) -> None:
        engine = create_engine(url)
        try:
            with engine.connect() as connection:
                tables = sorted(
                    name
                    for name in connection.execute(
                        text("select name from sqlite_master where type='table'")
                    ).scalars()
                    if not name.startswith('sqlite_')
                )
                indexes = connection.execute(
                    text(
                        "select tbl_name, name, sql from sqlite_master "
                        "where type='index' and name like 'uq_%' order by name"
                    )
                ).all()
            lines.append('[inspect] ' + label)
            lines.append('  tables: ' + ', '.join(tables))
            for table_name, index_name, sql in indexes:
                lines.append('  ' + table_name + '.' + index_name + ': ' + str(sql))
            lines.append('')
        finally:
            engine.dispose()

    run(['upgrade', 'head'])
    run(['current'])
    inspect('after upgrade head')
    run(['check'])
    run(['downgrade', 'base'])
    inspect('after downgrade base')
    run(['upgrade', 'head'])
    run(['current'])
    inspect('after second upgrade head')
    lines.append('# failures: %d' % failures)

    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(chr(10).join(lines) + chr(10), encoding='utf-8')
    if WORKDIR.exists():
        shutil.rmtree(WORKDIR, ignore_errors=True)
    print('migration log written: docs/checks/migration.log failures=%d' % failures)
    return 0 if failures == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
