"""Tests for generating the per-provider HTML summary."""

from pathlib import Path

from payments.html_output import (NO_LOGS_MESSAGE, PREVIOUS_RUN_MESSAGE, RERUN_NO_LOGS_MESSAGE,
                                  html_output)


def _generate_html(tmp_path: Path, rerun_providers: set[str] | None) -> str:
    log_file = tmp_path / 'trace.log'
    output_file = tmp_path / 'script_output.txt'
    html_file = tmp_path / 'summary.html'
    log_file.write_text('', encoding='utf-8')
    output_file.write_text(
        'energa 0,00      Home 01-01-2026\n'
        'pgnig  <unknown> Home <unknown> #Login error\n',
        encoding='utf-8',
    )

    html_output(log_file, output_file, html_file, add_header=False, rerun_providers=rerun_providers)

    return html_file.read_text(encoding='utf-8')


def test_empty_log_does_not_claim_previous_values_during_regular_run(tmp_path: Path) -> None:
    result = _generate_html(tmp_path, None)

    assert result.count(NO_LOGS_MESSAGE) == 2
    assert PREVIOUS_RUN_MESSAGE not in result


def test_empty_log_distinguishes_rerun_provider_from_previous_values(tmp_path: Path) -> None:
    result = _generate_html(tmp_path, {'pgnig'})

    assert RERUN_NO_LOGS_MESSAGE in result
    assert PREVIOUS_RUN_MESSAGE in result
