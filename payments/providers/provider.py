"""
    Base classes and utilities for payment data providers using Selenium.

    Includes:
    - Provider base class with login/logout logic and payment retrieval interface.
    - Credential helper for secure access to secrets.
    - PageElement dataclass for defining input/button locators.
"""
import os
import socket
import time
from urllib.error import URLError
from urllib.request import urlopen

from selenium.common.exceptions import NoSuchElementException, WebDriverException, TimeoutException
from selenium.webdriver.common.by import By

from browser import Browser, Locator, setup_logging
from payments.console import print_progress, print_done
from payments.payments import Payment
from payments.payments.exceptions import PaymentError
from payments.providers.auth_flow import BaseLogin, OneStageLogin
from payments.providers.secrets.core import Secrets, CredentialsError

log = setup_logging(__name__)

# === Shared constants ===

DEFAULT_LOGOUT_XPATH = (
    '//*[contains(string(), "Wyloguj") and not(.//*[contains(string(), "Wyloguj")])]'
)


class ProviderConfig:
    """
    Provider configuration
    """
    _initialized = False
    _mock_url = None

    @classmethod
    def service_url(cls, classname: str, base: str, url: str) -> str:
        """
        Returns mock server URL if server is running
        :return:
        """
        if not cls._initialized:
            cls._mock_url = cls.detect_mock_server()
            cls._initialized = True
        base_url = f'{cls._mock_url}/{classname}' if cls._mock_url else base
        return f'{base_url}/{url}'

    @staticmethod
    def detect_mock_server(base_url: str = 'http://127.0.0.1:5000') -> str | None:
        """
        Detect a local mockserver instance and route providers through it.
        Returns the configured base URL or None when no mockserver was detected.
        """
        env_name = 'PAYMENTS_MOCK_SERVER'
        if configured_url := os.getenv(env_name):
            log.debug('Using mock server from %s=%s', env_name, configured_url)
            os.environ['PAYMENTS_RUNNING_MOCK_SERVER'] = '1'
            return configured_url

        try:
            with urlopen(f'{base_url}/vectra', timeout=0.5) as response:
                if response.status >= 400:
                    return None
        except (TimeoutError, URLError, ValueError, socket.timeout):
            return None

        log.info('Detected local mock server at %s', base_url)
        os.environ['PAYMENTS_RUNNING_MOCK_SERVER'] = '1'
        return base_url

def _sleep_with_message(amount: int, message: str) -> None:
    """Sleep for `amount` seconds, logging a debug message first."""
    if amount:
        log.debug('%s: sleeping %s seconds', message, amount)
        time.sleep(amount)


class LoginError(PaymentError):
    """
    Login error
    """
    ...


class FetchError(PaymentError):
    """
    Payments fetch error
    """
    ...


class Provider:
    """Base class for a payment provider using Selenium."""

    def __init__(self,
                 url: str,
                 locations: tuple[str, ...],
                 user_input: Locator,
                 password_input: Locator,
                 logout_button: Locator | None = None,
                 overlay_buttons: list[Locator] | None = None,
                 needs_clear_user_profile: bool = False,
                 pre_login_delay: int = 0,
                 post_login_delay: int = 0,
                 login_success_element: Locator | None = None,
                 login_success_timeout: int = 30,
                 login_strategy: type[BaseLogin] = OneStageLogin):
        """
        :param url: URL of the login page
        :param locations: List of location names handled by this provider
        :param user_input: Locator for username input field
        :param password_input: Locator for password input field
        :param logout_button: Optional locator for logout button (default: "Wyloguj")
        :param overlay_buttons: Optional locator(s) for cookie consent or other overlays
        :param needs_clear_user_profile: True if providers web page needs clear user profile for proper operation
        False otherwise
        :param pre_login_delay: Sleep before the login form fill
        :param post_login_delay: Sleep after the login form submitted
        :param login_success_element: Optional element that confirms a completed login
        :param login_success_timeout: Maximum time to wait for the login confirmation element
        """
        self.url = url
        self.name = self.__class__.__name__.lower()
        self.locations = locations
        self._location_order = {location: i for i, location in enumerate(self.locations)}
        self.login_strategy = login_strategy(self.name, user_input, password_input,
                                             Secrets(self.name, 'username', 'password'))

        self.logout_button = logout_button or Locator(By.XPATH, DEFAULT_LOGOUT_XPATH)
        self.overlay_buttons = [] if overlay_buttons is None else overlay_buttons
        self.needs_clear_user_profile = needs_clear_user_profile
        self.pre_login_delay = pre_login_delay
        self.post_login_delay = post_login_delay
        self.login_success_element = login_success_element
        self.login_success_timeout = login_success_timeout
        self.logged_in = False  # TODO: consider refactoring after all providers have _is_logged_in implemented
        log.debug('Created service "%s" (URL: "%s")', self.name, self.url)

    def __repr__(self) -> str:
        """Provider name and list of supported locations."""
        return f'{self.name}: [{", ".join(map(str, self.locations))}]'

    def get_payments(self, browser: Browser) -> list[Payment]:
        """Log in and fetch payments, return fallback on failure."""
        with log.browser(browser):
            failure_reason = 'login failed'
            try:
                message = f'Getting payments for service {self.name}...'
                log.debug(message)
                print_progress('logging in...')
                self.login(browser)
                if self.logged_in:
                    failure_reason = 'fetch failed'
                    print_progress('fetching payments...')
                    payments = sorted(self._fetch_payments(browser),
                                      key=lambda value: self._location_order.get(value.location, float('inf')))
                    print_done('done.')
                else:
                    payments = self._default_payments('Login error', failure_reason)
            except (LoginError, FetchError, CredentialsError) as e:
                msg = f'{e.__class__.__name__}: {str(e)}'
                log.exception(msg)
                print(msg)
                log.web_error()
                payments = self._default_payments(e.reason, failure_reason)
            except Exception as e:
                msg = f'{e.__class__.__name__}: {str(e)}\nCannot get payments for service {self.name}!'
                log.exception(msg)
                print(msg)
                log.web_error()
                payments = self._default_payments(str(e), failure_reason)
            finally:
                self.logout(browser)
            return payments

    def load(self, browser: Browser) -> None:
        """ Opens the login page """
        log.debug('Opening "%s" in a new tab' % self.url)
        browser.open_in_new_tab(self.url)
        log.debug('Wating 2 seconds')
        browser.wait_for_page_inactive(2)
        self._close_overlays(browser)

    def login(self, browser: Browser, load: bool = True) -> None:
        """Perform login in the web application."""
        try:
            if load:
                self.load(browser)

            log.info('Logging into service...')
            if self._is_logged_in(browser):
                log.info('Already logged in.')
                self.logged_in = True
                return
            log.web_trace('pre-login')
            _sleep_with_message(self.pre_login_delay, 'Pre-login')

            self.login_strategy.execute(browser)
            log.debug('Form submitted')

            browser.wait_for_page_load_completed()
            browser.wait_for_page_inactive()
            _sleep_with_message(self.post_login_delay, 'Post-login')
            if self.login_success_element is not None:
                log.debug('Waiting for login success element %s...', self.login_success_element)
                self.logged_in = browser.wait_for_page_element(
                    self.login_success_element,
                    self.login_success_timeout,
                ) is not None
            else:
                self.logged_in = self.login_strategy.verify(browser)
            log.web_trace('post-login')
            log.info('Done.')
        except Exception as e:
            if 'Timed out receiving message from renderer' in str(e):
                # Let the further code decide if the page really failed to load
                return
            log.info('Cannot login into service: %s' % e)
            log.web_error()
            raise

    def logout(self, browser: Browser) -> None:
        """Click the logout button and wait for the page to finish logging out."""
        if not self.logged_in:
            log.debug("Not logged in into service '%s', skipping logout", self.name)
            return
        try:
            log.web_trace('pre-logout')
            browser.find_and_click_page_element_using_js(self.logout_button)
            browser.wait_for_page_inactive(2)
            log.web_trace('post-logout')
        except NoSuchElementException:
            log.debug('Cannot click logout button. Are we even logged in?')
        except WebDriverException:
            log.web_error()

    def service_url(self, base: str, url: str = '') -> str:
        """
        Calculates service URL either for mock server (if running) or real provider page
        :param base: Base URL
        :param url: Path under base URL, if applicable
        :return: Calculated service URL
        """
        return ProviderConfig.service_url(self.__class__.__name__.lower(), base, url)

    def get_url(self) -> str:
        """Must be overridden in subclasses to return an actual service url."""
        raise NotImplementedError(f'{self.__class__.__name__} must override get_url().')

    def _close_overlays(self, browser: Browser) -> None:
        for overlay_button in self.overlay_buttons:
            log.debug('Checking overlay button %s', overlay_button)
            webelement = browser.wait_for_page_element(overlay_button, 2)
            if webelement:
                log.debug('Overlay button %s found, closing', overlay_button)
                try:
                    browser.safe_click_page_element(overlay_button)
                    browser.wait_for_page_element_disappear(overlay_button, 2)
                except TimeoutException:
                    log.debug('Timeout expired waiting for button %s to disappear!', overlay_button)

    def _default_payments(self, message: str, failure_reason: str) -> list[Payment]:
        return [Payment(self.name,
                        location,
                        None,
                        None,
                        message,
                        failure_reason)
                for location in self.locations]

    def _is_logged_in(self, browser: Browser) -> bool:
        """Must be overridden in subclasses to return actual logged in state."""
        return False

    def _fetch_payments(self, browser: Browser) -> list[Payment]:
        """Must be overridden in subclasses to return actual payments."""
        raise NotImplementedError(f'{self.__class__.__name__} must override _fetch_payments().')

    def _get_location(self, name_string: str) -> str:
        """Return the first matching location from name_string or raise."""
        try:
            return next(location for location in self.locations if location in name_string)
        except StopIteration:
            log.error("Cannot find location for %s (input: '%s')",
                      self.name, name_string)
            raise RuntimeError(f'Cannot find a valid location for service {self.name}!')
