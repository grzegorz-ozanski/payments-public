"""Exercise the CI merge step without losing the provider run's trace."""
import json
import os
from pathlib import Path
import subprocess
import sys
from textwrap import dedent


WORKFLOW = Path(__file__).resolve().parents[2] / '.github' / 'workflows' / 'run-payments.yml'


def test_rerun_merge_preserves_trace(tmp_path: Path) -> None:
    workflow = WORKFLOW.read_text(encoding='utf-8')
    step = workflow.split('    - name: Merge rerun JSON and generate text output\n', 1)[1]
    step = step.split('\n    - name:', 1)[0]
    settings, command = step.split('      run: |\n', 1)

    trace = tmp_path / 'trace.log'
    trace_content = 'Processing service pewik...\nOriginal provider trace\n'
    trace.write_text(trace_content, encoding='utf-8')
    previous = tmp_path / 'previous.json'
    updated = tmp_path / 'updated.json'
    output = tmp_path / 'output.txt'
    merged = tmp_path / 'merged.json'
    previous.write_text(json.dumps({
        'pewik': {'payments': [{'location': 'Sezamowa', 'status': 'failure'}]},
    }), encoding='utf-8')
    updated.write_text(json.dumps({
        'pewik': {'payments': [{
            'location': 'Sezamowa', 'status': 'success',
            'amount': '38,18', 'due_date': '04-12-2026',
        }]},
    }), encoding='utf-8')

    env = os.environ | {
        'BROWSER_LOG_FILENAME': str(trace),
        'BROWSER_LOG_TO_CONSOLE': 'false',
        'PREVIOUS_SCRIPT_JSON': str(previous),
        'RERUN_SCRIPT_JSON': str(updated),
        'SCRIPT_OUTPUT': str(output),
        'SCRIPT_JSON': str(merged),
        'TEST_PYTHON': sys.executable,
        'PYTHONPATH': os.pathsep.join(sys.path),
    }
    # Apply the actual step's environment over the job environment, as Actions does.
    if '      env:\n' in settings:
        for line in settings.split('      env:\n', 1)[1].splitlines():
            if line.strip() and not line.lstrip().startswith('#'):
                name, value = line.strip().split(':', 1)
                env[name] = value.strip().strip("'\"")

    result = subprocess.run(
        ['pwsh', '-NoProfile', '-Command',
         'function python { & $env:TEST_PYTHON @args }\n' + dedent(command)],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert output.read_text(encoding='utf-8').split() == [
        'pewik', '38,18', 'Sezamowa', '04-12-2026',
    ]
    assert json.loads(merged.read_text(encoding='utf-8'))['pewik']['payments'][0]['status'] == 'success'
    assert trace.read_text(encoding='utf-8') == trace_content
