"""
    Application entrypoint unittests
"""

import argparse
import sys
import tempfile
from unittest.mock import patch, MagicMock

from _pytest.capture import CaptureFixture
from _pytest.monkeypatch import MonkeyPatch

from payments import main


def setup_args(monkeypatch: MonkeyPatch, output: str = '') -> None:
    """
    Setup test environment for main() function
    :param output: output file name
    :param monkeypatch:
    """
    monkeypatch.setattr('sys.argv', ['prog'])
    monkeypatch.setattr(main, 'parse_args', lambda: argparse.Namespace(
        clear_profile_on_exit=False,
        chrome_path=None,
        headless=True,
        list_providers=False,
        output=output,
        persistent_profile_dir='',
        provider='',
        trace=False,
        verbose=False,
        sort=None,
        filter=None,
        json=None,
        print_json=False
    ))
    monkeypatch.setattr(main, 'is_debugger_active', lambda: False)
    monkeypatch.setattr('payments.main.ProviderConfig.detect_mock_server', lambda: None)


def test_parse_args_defaults(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(sys, 'argv', ['prog'])
    args = main.parse_args()
    assert args.list_providers is False
    assert args.verbose is False
    assert args.trace is False
    assert args.provider == ''


def test_main_lists_providers_without_banner(monkeypatch: MonkeyPatch, capsys: CaptureFixture[str]) -> None:
    monkeypatch.setattr(main, 'parse_args', lambda: argparse.Namespace(
        list_providers=True
    ))
    monkeypatch.setattr(main, 'print_available_provider_names', lambda config_path=None: print('pgnig\nenerga'))

    result = main.main()

    out = capsys.readouterr().out.splitlines()
    assert result == 0
    assert 'Starting at' not in '\n'.join(out)
    assert out == ['pgnig', 'energa']


def test_main_prints_output(monkeypatch: MonkeyPatch, capsys: CaptureFixture[str]) -> None:
    setup_args(monkeypatch)
    with patch('payments.main.PaymentsManager') as mock_mgr_cls:
        dummy_mgr = MagicMock()
        dummy_mgr.collect.return_value = 'TEST_OUTPUT'
        mock_mgr_cls.return_value = dummy_mgr
        providers_list = MagicMock()
        providers_list.__getitem__.return_value = ['provider']
        monkeypatch.setattr(main, 'get_providers_list', lambda config_path=None: providers_list)

        main.main()
        out = capsys.readouterr().out
        assert 'TEST_OUTPUT' in out


def test_main_prints_mockserver_banner_to_stderr(
        monkeypatch: MonkeyPatch,
        capsys: CaptureFixture[str],
) -> None:
    """The mock warning is visible without contaminating parseable stdout."""
    setup_args(monkeypatch)
    monkeypatch.setattr(
        'payments.main.ProviderConfig.detect_mock_server',
        lambda: 'http://127.0.0.1:5000',
    )
    with patch('payments.main.PaymentsManager') as mock_mgr_cls:
        mock_mgr_cls.return_value.collect.return_value = 'TEST_OUTPUT'
        providers_list = MagicMock()
        providers_list.__getitem__.return_value = ['provider']
        monkeypatch.setattr(main, 'get_providers_list', lambda config_path=None: providers_list)

        main.main()

    captured = capsys.readouterr()
    assert 'MOCKSERVER DETECTED — USING MOCK DATA!' in captured.err
    assert 'MOCKSERVER DETECTED' not in captured.out


def test_main_writes_to_file(monkeypatch: MonkeyPatch) -> None:
    dummy_file = tempfile.NamedTemporaryFile(delete=False)
    dummy_path = dummy_file.name
    dummy_file.close()
    setup_args(monkeypatch, dummy_path)

    with patch('payments.main.PaymentsManager') as mock_mgr_cls:
        mgr = MagicMock()
        mgr.collect.return_value = 'WYNIK'
        mock_mgr_cls.return_value = mgr
        providers_list = MagicMock()
        providers_list.__getitem__.return_value = ['provider']
        monkeypatch.setattr(main, 'get_providers_list', lambda config_path=None: providers_list)

        main.main()

    with open(dummy_path, encoding='utf-8') as f:
        assert f.read().strip() == 'WYNIK'
