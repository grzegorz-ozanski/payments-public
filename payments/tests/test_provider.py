"""
    Basic unittests for the provider module.
"""
from typing import Any
from unittest.mock import Mock, patch

import pytest
from _pytest.capture import CaptureFixture
from selenium.webdriver.common.by import By

from browser import Locator
from payments.tests.mocks import DummyProvider, MockBrowser
from payments.payments import DueDate, Amount
from payments.payments.paymentslist import PaymentsList
from payments.providers.provider import Provider


def test_location_order_map() -> None:
    """Test if the location order map is generated correctly."""
    provider = Provider(
        url="",
        locations=('X', 'Y', 'Z'),
        user_input=Locator(By.ID, 'user'),
        password_input=Locator(By.ID, 'pass')
    )
    assert provider._location_order == {'X': 0, 'Y': 1, 'Z': 2}


def test_get_location_known() -> None:
    """Test if a known location is correctly extracted from a string."""
    provider = Provider(
        url="",
        locations=('Sezamowa', 'Bryla'),
        user_input=Locator(By.ID, 'u'),
        password_input=Locator(By.ID, 'p')
    )
    assert provider._get_location('Faktura: Sezamowa 123') == 'Sezamowa'


def test_get_location_unknown_logs_error(caplog: pytest.LogCaptureFixture) -> None:
    """Test if an unknown location raises an error and logs appropriately."""
    provider = Provider(
        url="",
        locations=('Bryla',),
        user_input=Locator(By.ID, 'u'),
        password_input=Locator(By.ID, 'p')
    )
    with caplog.at_level('ERROR', logger='providers.provider'):
        with pytest.raises(RuntimeError):
            provider._get_location('Nieznana')
        assert 'Cannot find location for provider' in caplog.text


def test_login_waits_for_explicit_success_element() -> None:
    """An SPA login is successful only after its confirmation element appears."""
    success_element = Locator(By.ID, 'dashboard')
    provider = Provider(
        url='',
        locations=(),
        user_input=Locator(By.ID, 'user'),
        password_input=Locator(By.ID, 'pass'),
        login_success_element=success_element,
        login_success_timeout=30,
    )
    browser = MockBrowser()
    with (patch.object(provider, 'load'),
          patch.object(provider.login_strategy, 'execute'),
          patch.object(provider.login_strategy, 'verify', return_value=False) as verify,
          patch.object(browser, 'wait_for_page_element', return_value=Mock()) as wait_for_success,
          patch('payments.providers.provider.log.web_trace')):
        provider.login(browser)

    wait_for_success.assert_called_once_with(success_element, 30)
    verify.assert_not_called()
    assert provider.logged_in is True


@pytest.mark.parametrize('error', [None, RuntimeError('private browser diagnostics')])
def test_login_failure_has_a_fixed_json_reason(error: Exception | None) -> None:
    provider = DummyProvider()
    provider.logged_in = False
    with patch.object(provider, 'login', side_effect=error), patch('payments.providers.provider.log.web_error'):
        payments = provider.get_payments(MockBrowser())

    entries = PaymentsList(payments).json()[provider.name]['payments']
    assert entries and all(item['reason'] == 'login failed' for item in entries)


@patch('payments.providers.secrets.core.Secret.get', return_value='dummy')
def test_payments_fetch_error(mock_cred: Any, capsys: CaptureFixture[str]) -> None:
    """Fetch errors remain distinct from login failures."""
    assert mock_cred is not None
    provider = DummyProvider(
        locations=('Sezamowa', 'Bryla', 'Hodowlana'),
    )
    with (patch.object(provider, '_fetch_payments', side_effect=RuntimeError('Awaria')),
          patch('payments.providers.provider.log.web_error')):
        payments = provider.get_payments(MockBrowser())
    assert all(p.failure_reason == 'fetch failed' for p in payments)
    assert [p.location for p in payments] == ['Sezamowa', 'Bryla', 'Hodowlana']
    assert all(p.due_date == DueDate.unknown and
               p.amount == Amount.unknown and
               p.provider == DummyProvider.default_name for p in payments)
    out, _ = capsys.readouterr()
    assert 'Cannot get payments for service dummyprovider!' in out


@patch('payments.providers.secrets.core.Secret.get', return_value='dummy')
def test_payment_sorting(mock_cred: Any) -> None:
    """Test whether payments are sorted according to known locations."""
    assert mock_cred is not None
    provider = DummyProvider(
        locations=('Sezamowa', 'Bryla', 'Hodowlana'),
    )
    payments = provider.get_payments(MockBrowser())
    assert [p.location for p in payments] == ['Sezamowa', 'Bryla', 'Nieznana']
