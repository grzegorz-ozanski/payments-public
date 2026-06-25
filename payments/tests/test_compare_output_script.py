from pathlib import Path
import subprocess


SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "compare-output.ps1"


def run_compare(actual: Path, expected: Path, result_json: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "pwsh",
            "-File",
            str(SCRIPT),
            str(actual),
            str(expected),
            "-ResultJson",
            str(result_json),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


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
