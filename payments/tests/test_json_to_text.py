"""Regression tests for merging provider results after a partial rerun."""

import json
import sys
from pathlib import Path

import pytest

from payments.json_to_text import JsonDict, main


FIRST_PAYMENT = {
    'location': 'Sezamowa', 'amount': '38,18', 'due_date': '04-12-2026',
    'status': 'success', 'comment': '', 'reason': '',
}
SECOND_PAYMENT = {
    'location': 'Sezamowa', 'amount': '84,03', 'due_date': '19-11-2026',
    'status': 'success', 'comment': '', 'reason': '',
}
FAILED_PAYMENT = {
    'location': 'Sezamowa', 'amount': '<unknown>', 'due_date': '01-01-0001',
    'status': 'failure', 'comment': 'Login failed', 'reason': 'Login failed',
}


def run_conversion(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        previous: JsonDict,
        *updates: JsonDict,
) -> tuple[str, JsonDict]:
    source = tmp_path / 'previous.json'
    source.write_text(json.dumps(previous), encoding='utf-8')
    output = tmp_path / 'output.txt'
    merged = tmp_path / 'merged.json'
    args = ['json_to_text', '-i', str(source), '-o', str(output), '-j', str(merged)]
    if updates:
        args.append('-u')
        for index, update in enumerate(updates):
            update_file = tmp_path / f'update-{index}.json'
            update_file.write_text(json.dumps(update), encoding='utf-8')
            args.append(str(update_file))
    monkeypatch.setattr(sys, 'argv', args)

    assert main() == 0

    return output.read_text(encoding='utf-8'), json.loads(merged.read_text(encoding='utf-8'))


def test_rerun_keeps_distinct_invoices_for_the_same_location(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    previous = {'pewik': {'payments': [FAILED_PAYMENT, FAILED_PAYMENT], 'time': '30.00'}}
    update = {'pewik': {'payments': [FIRST_PAYMENT, SECOND_PAYMENT], 'time': '12.86'}}

    output, merged = run_conversion(tmp_path, monkeypatch, previous, update)

    assert [line.split() for line in output.splitlines()] == [
        ['pewik', '38,18', 'Sezamowa', '04-12-2026'],
        ['pewik', '84,03', 'Sezamowa', '19-11-2026'],
    ]
    assert merged == update


@pytest.mark.parametrize('old_payments, new_payments', [
    ([FAILED_PAYMENT], [FIRST_PAYMENT, SECOND_PAYMENT]),
    ([FAILED_PAYMENT, FAILED_PAYMENT], [FIRST_PAYMENT]),
    ([FAILED_PAYMENT, FIRST_PAYMENT], [SECOND_PAYMENT]),
    ([FAILED_PAYMENT], []),
    ([FAILED_PAYMENT, FAILED_PAYMENT], [FAILED_PAYMENT]),
])
def test_rerun_replaces_the_complete_provider_result(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        old_payments: list[JsonDict],
        new_payments: list[JsonDict],
) -> None:
    previous = {'pewik': {'payments': old_payments, 'time': '30.00'}}
    update = {'pewik': {'payments': new_payments, 'time': '12.86'}}

    output, merged = run_conversion(tmp_path, monkeypatch, previous, update)

    assert merged == update
    assert len(output.splitlines()) == (len(new_payments) or 1)
    if not new_payments:
        assert output.strip() == ''


def test_merge_preserves_providers_without_updates_and_reads_multiple_update_files(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    unchanged = {'payments': [FIRST_PAYMENT], 'time': '3.00', 'metadata': 'keep'}
    previous = {
        'pewik': {'payments': [FAILED_PAYMENT], 'time': '30.00'},
        'energa': unchanged,
        'opec': {'payments': [FAILED_PAYMENT], 'time': '20.00'},
    }
    pewik_update = {'pewik': {'payments': [FIRST_PAYMENT, SECOND_PAYMENT], 'time': '12.86'}}
    opec_update = {'opec': {'payments': [SECOND_PAYMENT]}}

    output, merged = run_conversion(tmp_path, monkeypatch, previous, pewik_update, opec_update)

    assert merged == {
        'pewik': pewik_update['pewik'],
        'energa': unchanged,
        'opec': {'payments': [SECOND_PAYMENT], 'time': '20.00'},
    }
    assert [line.split()[0] for line in output.splitlines()] == ['pewik', 'pewik', 'energa', 'opec']


def test_conversion_without_updates_keeps_original_json(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    previous = {'pewik': {'payments': [FIRST_PAYMENT, SECOND_PAYMENT], 'time': '12.86'}}

    output, merged = run_conversion(tmp_path, monkeypatch, previous)

    assert merged == previous
    assert [line.split()[1] for line in output.splitlines()] == ['38,18', '84,03']
