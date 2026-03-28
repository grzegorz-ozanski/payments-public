"""Nordhome blueprint for the local mock portal."""

from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup, Tag
from flask import Blueprint, redirect, request, url_for
from werkzeug.wrappers import Response

from mockserver.providers.common import MockPageParams, provider_params_from_request

BASE_PATH = "/nordhome/content/InetObsKontr"
LOGIN_PATH = f"{BASE_PATH}/login"
HOME_PATH = f"{BASE_PATH}/home"
ASSET_BASE_PATH = "/nordhome/iok"
CONTENT_DIR = Path(__file__).resolve().parents[0] / "content"
LOGIN_HTML = CONTENT_DIR / "login.html"
PAYMENTS_HTML = CONTENT_DIR / "payments.html"

bp = Blueprint("nordhome", __name__)

LOGIN_SOUP = BeautifulSoup(LOGIN_HTML.read_text(encoding="utf-8"), "html.parser")
PAYMENTS_SOUP = BeautifulSoup(PAYMENTS_HTML.read_text(encoding="utf-8"), "html.parser")

DEFAULT_LOCATION = "Bryla"
DEFAULT_AMOUNT = "452,17"
DEFAULT_DUE_DATE = "10.04.2026"


@bp.get("/")
def root() -> Response:
    """Redirect the blueprint root to the Nordhome login page."""
    return redirect(url_for("nordhome.nordhome_login"))


@bp.get(f"{BASE_PATH}/")
def nordhome_index() -> Response:
    """Mirror the portal base path and forward it to the login page."""
    return redirect(url_for("nordhome.nordhome_login"))


@bp.get(f"{BASE_PATH}/login")
def nordhome_login() -> str:
    """Render the login page variant selected by the optional scenario query param."""
    params = provider_params_from_request(
        request,
        "nordhome",
        default_location=DEFAULT_LOCATION,
        default_amount=DEFAULT_AMOUNT,
        default_due_date=DEFAULT_DUE_DATE,
    )
    return _render_login_page(params=params)


@bp.post(f"{BASE_PATH}/mock-login")
def nordhome_mock_login() -> Response:
    """Validate mock credentials and redirect either to the home page or the error state."""
    params = provider_params_from_request(
        request,
        "nordhome",
        default_location=DEFAULT_LOCATION,
        default_amount=DEFAULT_AMOUNT,
        default_due_date=DEFAULT_DUE_DATE,
    )
    username = request.form.get("nazwaUzytkownika", "")
    password = request.form.get("haslo", "")

    if params.scenario == "error":
        error_params = MockPageParams("error", params.location, params.amount, params.due_date)
        return redirect(f"{error_params.to_url(LOGIN_PATH)}#mainbox")

    if not username or not password:
        error_params = MockPageParams("error", params.location, params.amount, params.due_date)
        return redirect(f"{error_params.to_url(LOGIN_PATH)}#mainbox")

    return redirect(params.to_url(HOME_PATH))


@bp.get(f"{BASE_PATH}/home")
def nordhome_home() -> str:
    """Render the post-login home page for the selected mock scenario."""
    params = provider_params_from_request(
        request,
        "nordhome",
        default_location=DEFAULT_LOCATION,
        default_amount=DEFAULT_AMOUNT,
        default_due_date=DEFAULT_DUE_DATE,
    )
    return _render_home_page(params=params)


@bp.get(f"{BASE_PATH}/mock-logout")
def nordhome_mock_logout() -> Response:
    """Simulate logout by returning the browser to the login page."""
    return redirect(url_for("nordhome.nordhome_login"))


@bp.get(f"{ASSET_BASE_PATH}/<path:_asset_path>")
def nordhome_asset(_asset_path: str) -> Response:
    """Return a tiny placeholder payload for archived Nordhome asset URLs."""
    if _asset_path.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
        return Response(b"", mimetype="image/png")
    return Response("", mimetype="text/plain")


def _remove_external_scripts(soup: BeautifulSoup) -> None:
    """Strip original external scripts so the archived HTML stays static inside the mock."""
    for script in soup.find_all("script", src=True):
        script.decompose()


def _append_helper_script(soup: BeautifulSoup, script_content: str) -> None:
    """Append inline JavaScript used to adapt a captured page to mock-server behavior."""
    body = soup.body
    assert body is not None
    tag = soup.new_tag("script")
    tag.string = script_content
    body.append(tag)


def _clone_soup(source: BeautifulSoup) -> BeautifulSoup:
    """Return a fresh soup instance to avoid mutating the shared HTML template."""
    return BeautifulSoup(str(source), "html.parser")


def _configure_location(soup: BeautifulSoup, *, location: str | None) -> None:
    """Expose the selected location in the account header on the home page."""
    if location is None:
        return

    location_header = soup.select_one("div.nav-account-header")
    if isinstance(location_header, Tag):
        location_header.clear()
        location_header.append(f"Mock location: {location}")


def _configure_amount_and_due_date(soup: BeautifulSoup, *, amount: str | None, due_date: str | None) -> None:
    """Insert or update the IOK selectors expected by the provider."""
    finance_box = soup.select_one("div.home-finance")
    if not isinstance(finance_box, Tag):
        finance_box = soup.select_one("div.home-container")
    if not isinstance(finance_box, Tag):
        return

    payment_anchor = finance_box.select_one("a.home-topay")
    if not isinstance(payment_anchor, Tag):
        payment_anchor = soup.new_tag("a", attrs={"class": "home-topay wcag bg wait ng-star-inserted", "href": "#"})
        finance_box.insert(0, payment_anchor)

    header = payment_anchor.select_one(".home-header")
    if not isinstance(header, Tag):
        header = soup.new_tag("span", attrs={"class": "home-header ng-star-inserted"})
        header.string = "Upcoming payments"
        payment_anchor.append(header)

    amount_tag = payment_anchor.select_one("span.home-amount")
    if not isinstance(amount_tag, Tag):
        amount_tag = soup.new_tag("span", attrs={"class": "home-amount"})
        payment_anchor.append(amount_tag)
    if amount is not None:
        amount_tag.clear()
        amount_tag.append(amount)
        amount_small = soup.new_tag("small")
        amount_small.string = "zł"
        amount_tag.append(" ")
        amount_tag.append(amount_small)

    due_date_container = payment_anchor.select_one("span.home-info")
    if not isinstance(due_date_container, Tag):
        due_date_container = soup.new_tag("span", attrs={"class": "home-info ng-star-inserted"})
        payment_anchor.append(due_date_container)
    if due_date is not None:
        due_date_container.clear()
        due_date_container.append("Date of payment: ")
        due_date_span = soup.new_tag("span")
        due_date_span.string = due_date
        due_date_container.append(due_date_span)

    no_overdue_header = payment_anchor.select_one("span.home-header.nopayments")
    if isinstance(no_overdue_header, Tag):
        no_overdue_header["class"] = "home-header ng-star-inserted"
        no_overdue_header.string = "Upcoming payments"


def _render_login_page(*, params: MockPageParams) -> str:
    """Prepare the captured login page HTML so Selenium can submit the mock form."""
    soup = _clone_soup(LOGIN_SOUP)
    _remove_external_scripts(soup)

    form = soup.select_one("form.login-form")
    if form is not None:
        form["method"] = "post"
        form["action"] = params.to_url(f"{BASE_PATH}/mock-login")

    password_input = soup.select_one('[aria-labelledby="haslo"]')
    if password_input is not None:
        password_input["name"] = "haslo"

    login_button = soup.select_one("button.login-btn")
    if login_button is not None:
        login_button["type"] = "submit"

    msg_boxes = soup.select("div.msg-box.basic.fail.redBg")
    message = "Invalid credentials" if params.scenario == "error" else ""
    for index, box in enumerate(msg_boxes):
        box.string = message if index == 0 else ""

    _append_helper_script(
        soup,
        """
        document.title = 'Nordhome mock - login';
        const userInput = document.querySelector('[aria-labelledby="login"]');
        if (userInput) {
          userInput.focus();
        }
        """,
    )
    return str(soup)


def _render_home_page(*, params: MockPageParams) -> str:
    """Prepare the captured home page HTML and inject scenario-specific payment states."""
    soup = _clone_soup(PAYMENTS_SOUP)
    _remove_external_scripts(soup)

    logout_button = soup.select_one("button.wcag.bg.navTxtColor")
    if logout_button is not None:
        logout_button["type"] = "button"
        logout_button["onclick"] = f"window.location.assign('{BASE_PATH}/mock-logout');"

    _configure_location(soup, location=params.location)

    if params.scenario == "no_overdue":
        amount = soup.select_one("span.home-amount")
        if amount is not None:
            amount.decompose()

        due_date = soup.select_one("span.home-info")
        if due_date is not None:
            due_date.decompose()

        header = soup.select_one("h2.home-header")
        if header is not None:
            replacement = soup.new_tag(
                "span",
                attrs={
                    "class": "home-header nopayments greenColor greenIconBefore ng-star-inserted",
                },
            )
            replacement.string = "No outstanding payments"
            header.replace_with(replacement)

    elif params.scenario == "timeout":
        amount = soup.select_one("span.home-amount")
        if amount is not None:
            amount.decompose()
    else:
        _configure_amount_and_due_date(soup, amount=params.amount, due_date=params.due_date)

    _append_helper_script(
        soup,
        """
        document.title = 'Nordhome mock - home';
        """,
    )
    return str(soup)
