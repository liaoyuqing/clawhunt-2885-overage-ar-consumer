'''Run the suite once and store its output as docs/checks/pytest.log.'''
from __future__ import annotations

import subprocess
import sys
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / 'docs' / 'checks' / 'pytest.log'


def scrub(text: str) -> str:
    '''Hide local absolute paths; everything else stays verbatim.'''
    replacements = (
        (str(ROOT), 'REPO_ROOT'),
        (str(ROOT).replace(chr(92), '/'), 'REPO_ROOT'),
        (sys.prefix, 'PYTHON_PREFIX'),
        (sys.executable, 'PYTHON_EXE'),
    )
    for needle, label in replacements:
        if needle:
            text = text.replace(needle, label)
    text = re.sub(r'[A-Za-z]:[\\/][^\s\'\"]*', 'LOCAL_PATH', text)
    text = re.sub(r'/(?:home|Users)/[^\s\'\"]*', 'LOCAL_PATH', text)
    return text


def main() -> int:
    proc = subprocess.run(
        [sys.executable, '-m', 'pytest', '-v'],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    body = scrub(proc.stdout + proc.stderr)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(
        '# command: python -m pytest -v   (run from the repository root)'
        + chr(10)
        + '# plain local paths are shown as REPO_ROOT / PYTHON_EXE'
        + chr(10)
        + body
        + chr(10)
        + '# exit code: %d' % proc.returncode
        + chr(10),
        encoding='utf-8',
    )
    summary = [line for line in body.splitlines() if ' passed' in line or ' failed' in line]
    print('pytest log written: docs/checks/pytest.log')
    print(summary[-1] if summary else body[-200:])
    return proc.returncode


if __name__ == '__main__':
    raise SystemExit(main())
