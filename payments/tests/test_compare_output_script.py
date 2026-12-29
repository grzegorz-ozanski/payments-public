import json
import os
from pathlib import Path
import subprocess

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "compare-output.ps1"


def run_compare(actual: Path, expected: Path, result_json: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "pwsh",
            "-File",
            str(SCRIPT),
            str(actual),
            str(expected),
            "-ComparedActual", str(actual.parent / "compared-actual.txt"),
            "-ComparedExpected", str(actual.parent / "compared-expected.txt"),
            "-Diff", str(actual.parent / "diff.txt"),
            "-ResultJson",
            str(result_json),
        ],
        env=os.environ | {"GITHUB_OUTPUT": str(actual.parent / "github-output")},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_diff_symbols_in_unchanged_text_are_not_operations(tmp_path: Path) -> None:
    actual = tmp_path / "actual.txt"
    expected = tmp_path / "expected.txt"
    for path in (actual, expected):
        path.write_text("service 12,00 Home 01-03-2026 #➕ ➖\n", encoding="utf-8")

    result = run_compare(actual, expected, tmp_path / "missing.json")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "github-output").read_text().splitlines() == ["status=unchanged"]
    assert not (tmp_path / "diff.txt").exists()


def test_first_payment_with_empty_reference(tmp_path: Path) -> None:
    actual = tmp_path / "actual.txt"
    expected = tmp_path / "expected.txt"
    actual.write_text("service 12,00 Home 01-03-2026\n", encoding="utf-8")
    expected.write_bytes(b"")

    result = run_compare(actual, expected, tmp_path / "missing.json")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "compared-expected.txt").read_bytes() == b""
    assert (tmp_path / "github-output").read_text().splitlines() == [
        "status=changed", "notices<<EOF", "New payment detected.", "EOF",
    ]


def test_compare_output_treats_zero_amount_due_date_as_today(tmp_path: Path) -> None:
    today = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", "Get-Date -Format 'dd-MM-yyyy'"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    actual = tmp_path / "actual.txt"
    expected = tmp_path / "expected.txt"
    result_json = tmp_path / "result.json"

    actual.write_text(
        f"energa     0,00    Bryla     {today}\nmultimedia 90,00   Hodowlana 31-03-2026\n",
        encoding="utf-8",
    )
    expected.write_text(
        "energa     0,00    Bryla     13-03-2026\nmultimedia 90,00   Hodowlana 31-03-2026\n",
        encoding="utf-8",
    )
    result_json.write_text('{"energa":{"payments":[{"status":"success"}]}}', encoding="utf-8")

    result = run_compare(actual, expected, result_json)

    assert result.returncode == 0
    assert "No changes." in result.stdout
    assert (tmp_path / "github-output").read_text().splitlines() == ["status=unchanged"]


def test_compare_output_ignores_any_due_date_for_zero_amount(tmp_path: Path) -> None:
    actual = tmp_path / "actual.txt"
    expected = tmp_path / "expected.txt"
    result_json = tmp_path / "result.json"

    actual.write_text(
        "energa     0,00    Bryla     24-03-2026\nmultimedia 90,00   Hodowlana 31-03-2026\n",
        encoding="utf-8",
    )
    expected.write_text(
        "energa     0,00    Bryla     13-03-2026\nmultimedia 90,00   Hodowlana 31-03-2026\n",
        encoding="utf-8",
    )
    result_json.write_text('{"energa":{"payments":[{"status":"success"}]}}', encoding="utf-8")

    result = run_compare(actual, expected, result_json)

    assert result.returncode == 0
    assert "No changes." in result.stdout


def test_compare_output_keeps_non_zero_amount_due_date_strict(tmp_path: Path) -> None:
    today = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", "Get-Date -Format 'dd-MM-yyyy'"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    actual = tmp_path / "actual.txt"
    expected = tmp_path / "expected.txt"
    result_json = tmp_path / "result.json"

    actual.write_text(
        f"energa     15,00   Bryla     {today}\nmultimedia 90,00   Hodowlana 31-03-2026\n",
        encoding="utf-8",
    )
    expected.write_text(
        "energa     15,00   Bryla     13-03-2026\nmultimedia 90,00   Hodowlana 31-03-2026\n",
        encoding="utf-8",
    )
    result_json.write_text('{"energa":{"payments":[{"status":"success"}]}}', encoding="utf-8")

    result = run_compare(actual, expected, result_json)

    assert result.returncode == 0
    assert "Differences found:" in result.stdout


def test_compare_output_handles_multiline_diff_without_provider_binding_error(tmp_path: Path) -> None:
    actual = tmp_path / "actual.txt"
    expected = tmp_path / "expected.txt"
    result_json = tmp_path / "result.json"

    actual.write_text(
        'energa     <unknown> Bryla     <unknown> #Message: no such element\n'
        '  (Session info: chrome=145.0.7632.26)\n'
        'Stacktrace:\n'
        '#0 0x123 <unknown>\n',
        encoding="utf-8",
    )
    expected.write_text(
        "energa     0,00    Bryla     13-03-2026\n",
        encoding="utf-8",
    )
    result_json.write_text('{"energa":{"payments":[{"status":"success"}]}}', encoding="utf-8")

    result = run_compare(actual, expected, result_json)

    assert result.returncode == 0
    assert "Differences found:" in result.stdout
    assert "Cannot bind argument to parameter 'Providers'" not in result.stderr


def test_notices_report_each_reason_once_without_private_data(tmp_path: Path) -> None:
    expected = tmp_path / "reference.txt"
    actual = tmp_path / "actual.txt"
    result_json = tmp_path / "result.json"
    expected.write_text(
        "first 0,00 Home 01-02-2026\n"
        "first 91,32 Office 02-02-2026\n"
        "second 14,17 Home 03-02-2026\n",
        encoding="utf-8",
    )
    actual.write_text(
        "first 42,15 Home 04-02-2026\n"
        "first 0,00 Office 05-02-2026\n"
        "second <unknown> Home <unknown> #private error with account number\n"
        "Stacktrace: internal browser details here\n"
        "second <unknown> Office <unknown> #private error\n",
        encoding="utf-8",
    )
    result_json.write_text(json.dumps({
        "first": {"payments": [{"status": "success"}]},
        "second": {"payments": [{"status": "failure", "reason": "login failed"}]},
    }), encoding="utf-8")

    result = run_compare(actual, expected, result_json)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "github-output").read_text().splitlines() == [
        "status=changed", "notices<<EOF",
        "Could not log in to a provider.",
        "New payment detected.",
        "Payment balance cleared.",
        "EOF",
    ]
    report = json.loads(result_json.read_text(encoding="utf-8"))
    assert report["first"]["payments"][0]["reason"] == "diff changed"
    # The email used the login failure, but the report keeps only the latest reason.
    assert report["second"]["payments"][0] == {"status": "failure", "reason": "diff changed"}


@pytest.mark.parametrize("new_rows, notice", [
    ("service 17,22 Home 02-03-2026\nservice 17,22 Home 01-03-2026", "New payment detected."),
    ("service 0,00 Home 01-03-2026", "Payment balance cleared."),
    ("service 18,22 Home 01-03-2026", "Other payment details changed."),
    ("service <unknown> Home <unknown> #Login error", "Could not log in to a provider."),
    ("service <unknown> Home <unknown> #Timeout", "Could not retrieve complete payment details."),
    ("service 0,00 Home 01-03-2026 #Cannot open invoices", "Could not retrieve complete payment details."),
])
def test_notices_for_multiple_invoices(tmp_path: Path, new_rows: str, notice: str) -> None:
    expected = tmp_path / "reference.txt"
    actual = tmp_path / "actual.txt"
    unchanged = "service 53,12 Home 04-03-2026\n"
    previous = "service 17,22 Home 02-03-2026\n"
    expected.write_text(unchanged + previous, encoding="utf-8")
    actual.write_text(unchanged + new_rows + "\n", encoding="utf-8")

    result = run_compare(actual, expected, tmp_path / "missing.json")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "github-output").read_text().splitlines() == [
        "status=changed", "notices<<EOF", notice, "EOF",
    ]
