"""Verify that converting payment data leaves browser logging untouched."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize('previous_log', [None, 'existing browser trace'])
def test_conversion_without_browser(tmp_path: Path, previous_log: str | None) -> None:
    source = tmp_path / 'input.json'
    payment = {'location': 'Sezamowa', 'amount': '38,18', 'due_date': '04-12-2026'}
    source.write_text(json.dumps({'opec': {'payments': [payment]}}), encoding='utf-8')
    log_file = tmp_path / 'trace.log'
    if previous_log is not None:
        log_file.write_text(previous_log, encoding='utf-8')

    # Other tests may already have imported the browser in the pytest process.
    script = """
import sys
from payments.json_to_text import main

result = main()
unexpected = {'browser', 'selenium'}.intersection(sys.modules)
if unexpected:
    raise SystemExit(f'Unexpected imports {unexpected}')
raise SystemExit(result)
"""
    result = subprocess.run(
        [sys.executable, '-B', '-c', script, '-i', str(source)],
        cwd=tmp_path,
        env={**os.environ, 'PYTHONPATH': str(Path(__file__).resolve().parents[2]),
             'BROWSER_LOG_FILENAME': str(log_file)},
        capture_output=True, text=True, timeout=15,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ['opec', '38,18', 'Sezamowa', '04-12-2026']
    if previous_log is None:
        assert not log_file.exists()
    else:
        assert log_file.read_text(encoding='utf-8') == previous_log
