"""Actum blueprint for the local mock portal."""

from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup, Tag
from flask import Blueprint, Request, redirect, request, url_for
from werkzeug.wrappers import Response

from mockserver.providers.common import MockPageParams, append_helper_script, provider_params_from_request

from mockserver.providers.iok.common import iok_login, iok_render_login_page, iok_render_home_page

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
    """
    Actum provider parameters from request
    """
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
    return iok_login(params, LOGIN_PATH, HOME_PATH)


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
    return iok_render_login_page(params=params, login_soup=LOGIN_SOUP, base_path=BASE_PATH)


def _render_home_page(*, params: MockPageParams) -> str:
    """Prepare the captured home page HTML and inject scenario-specific payment states."""
    soup =  iok_render_home_page(params=params, payments_soup=PAYMENTS_SOUP, base_path=BASE_PATH,
                                 location_factory=_configure_location,
                                 amount_and_due_date_factory=_configure_amount_and_due_date)
    append_helper_script(
        soup,
        """
        document.title = 'Actum mock - home';
        """,
    )
    return str(soup)
