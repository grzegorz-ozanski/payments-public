"""Nordhome blueprint for the local mock portal."""

from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup, Tag
from flask import Blueprint, Request, redirect, request, url_for
from werkzeug.wrappers import Response

from mockserver.providers.common import MockPageParams, append_helper_script, provider_params_from_request

from mockserver.providers.iok.common import iok_login, iok_render_login_page, iok_render_home_page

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

def nordhome_parameters_from_request(
    page_request: Request,
    default_location: str = DEFAULT_LOCATION,
    default_amount: str = DEFAULT_AMOUNT,
    default_due_date: str = DEFAULT_DUE_DATE
) ->  MockPageParams:
    """
    Actum provider parameters from request
    """
    params = provider_params_from_request(
        page_request,
        "nordhome",
        default_location=default_location,
        default_amount=default_amount,
        default_due_date=default_due_date,
    )
    params.due_date = (params.due_date or default_due_date).replace('-', '.')
    return params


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
    params = nordhome_parameters_from_request(request)
    return _render_login_page(params=params)


@bp.post(f"{BASE_PATH}/mock-login")
def nordhome_mock_login() -> Response:
    """Validate mock credentials and redirect either to the home page or the error state."""
    params = nordhome_parameters_from_request(request)
    return iok_login(params, LOGIN_PATH, HOME_PATH)


@bp.get(f"{BASE_PATH}/home")
def nordhome_home() -> str:
    """Render the post-login home page for the selected mock scenario."""
    params = nordhome_parameters_from_request(request)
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
    return iok_render_login_page(params=params, login_soup=LOGIN_SOUP, base_path=BASE_PATH)


def _render_home_page(*, params: MockPageParams) -> str:
    """Prepare the captured home page HTML and inject scenario-specific payment states."""
    soup =  iok_render_home_page(params=params, payments_soup=PAYMENTS_SOUP, base_path=BASE_PATH,
                                 location_factory=_configure_location,
                                 amount_and_due_date_factory=_configure_amount_and_due_date)

    append_helper_script(
        soup,
        """
        document.title = 'Nordhome mock - home';
        """,
    )
    return str(soup)
