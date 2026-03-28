"""Actum blueprint for the local mock portal."""

from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup, Tag
from flask import Blueprint, redirect, request, url_for
from flask import Request
from werkzeug.wrappers import Response

from mockserver.providers.common import MockPageParams, provider_params_from_request

BASE_PATH = "/actum/InetObsKontr"
LOGIN_PATH = f"{BASE_PATH}/LoginPage"
HOME_PATH = f"{BASE_PATH}/home"
ASSET_BASE_PATH = BASE_PATH
CONTENT_DIR = Path(__file__).resolve().parents[0] / "content"
LOGIN_HTML = CONTENT_DIR / "login.html"
PAYMENTS_HTML = CONTENT_DIR / "payments.html"

bp = Blueprint("actum", __name__)

LOGIN_SOUP = BeautifulSoup(LOGIN_HTML.read_text(encoding="utf-8"), "html.parser")
PAYMENTS_SOUP = BeautifulSoup(PAYMENTS_HTML.read_text(encoding="utf-8"), "html.parser")

DEFAULT_LOCATION = "Hodowlana"
DEFAULT_AMOUNT = "1 157,70"
DEFAULT_DUE_DATE = "20.03.2026"

def actum_parameters_from_request(
    page_request: Request,
    default_location: str = DEFAULT_LOCATION,
    default_amount: str = DEFAULT_AMOUNT,
    default_due_date: str = DEFAULT_DUE_DATE
) ->  MockPageParams:
    params = provider_params_from_request(
        page_request,
        "actum",
        default_location=default_location,
        default_amount=default_amount,
        default_due_date=default_due_date,
    )
    params.due_date = (params.due_date or default_due_date).replace('-', '.')
    return params


@bp.get("/")
def root() -> Response:
    """Redirect the blueprint root to the Actum login page."""
    return redirect(url_for("actum.actum_login"))


@bp.get(f"{BASE_PATH}/")
def actum_index() -> Response:
    """Mirror the portal base path and forward it to the login page."""
    return redirect(url_for("actum.actum_login"))


@bp.get(f"{BASE_PATH}/LoginPage")
def actum_login() -> str:
    """Render the login page variant selected by the optional scenario query param."""
    params = actum_parameters_from_request(request)
    return _render_login_page(params=params)


@bp.post(f"{BASE_PATH}/mock-login")
def actum_mock_login() -> Response:
    """Validate mock credentials and redirect either to the home page or the error state."""
    params =  actum_parameters_from_request(request)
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
def actum_home() -> str:
    """Render the post-login home page for the selected mock scenario."""
    params =  actum_parameters_from_request(request)
    return _render_home_page(params=params)


@bp.get(f"{BASE_PATH}/mock-logout")
def actum_mock_logout() -> Response:
    """Simulate logout by returning the browser to the login page."""
    return redirect(url_for("actum.actum_login"))


@bp.get(f"{ASSET_BASE_PATH}/<path:_asset_path>")
def actum_asset(_asset_path: str) -> Response:
    """Return a tiny placeholder payload for archived Actum asset URLs."""
    if _asset_path.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")):
        return Response(b"", mimetype="image/png")
    if _asset_path.endswith((".css", ".js", ".json", ".webmanifest")):
        return Response("", mimetype="text/plain")
    return Response("", mimetype="application/octet-stream")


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
        location_header.append(f"Mock location: {location} ")
        return

    home_container = soup.select_one("div.home-container")
    if not isinstance(home_container, Tag):
        return

    location_tag = soup.new_tag("p", attrs={"class": "mock-location"})
    location_tag.string = f"Mock location: {location}"
    home_container.insert(0, location_tag)


def _configure_amount_and_due_date(soup: BeautifulSoup, *, amount: str | None, due_date: str | None) -> None:
    """Update the captured payment summary with mock amount and due date."""
    amount_tag = soup.select_one("span.home-amount")
    if isinstance(amount_tag, Tag) and amount is not None:
        amount_tag.clear()
        amount_tag.append(amount)
        amount_small = soup.new_tag("small")
        amount_small.string = "zł"
        amount_tag.append(" ")
        amount_tag.append(amount_small)

    due_date_container = soup.select_one("span.home-info")
    if isinstance(due_date_container, Tag) and due_date is not None:
        due_date_span = due_date_container.find("span", class_="ng-star-inserted")
        if isinstance(due_date_span, Tag):
            due_date_span.string = due_date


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
        document.title = 'Actum mock - login';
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
        document.title = 'Actum mock - home';
        """,
    )
    return str(soup)
