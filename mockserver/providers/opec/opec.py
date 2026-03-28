"""OPEC blueprint for the local mock portal."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from werkzeug.wrappers import Response

from bs4 import BeautifulSoup, Tag
from flask import Blueprint, redirect, request, url_for

from mockserver.providers.common import MockPageParams, provider_mock_data

BASE_PATH = "/opec"
LOGIN_PATH = f"{BASE_PATH}/"
LOGIN_POST_PATH = f"{BASE_PATH}/Account/LogOn"
HOME_PATH = f"{BASE_PATH}/mock-home"
MONTH_PATH = f"{BASE_PATH}/mock-month"
LOGOUT_PATH = f"{BASE_PATH}/mock-logout"
ASSET_BASE_PATH = BASE_PATH
DEFAULT_LOCATION = "Sezamowa"
DEFAULT_AMOUNT = "2 224,08"
MATCH_DUE_DATE = "2026-03-15"
CONTENT_DIR = Path(__file__).resolve().parent / "content"
LOGIN_HTML = CONTENT_DIR / "login.html"
HOME_HTML = CONTENT_DIR / "home.html"
MONTH_HTML = CONTENT_DIR / "month.html"

bp = Blueprint("opec", __name__)

LOGIN_SOUP = BeautifulSoup(LOGIN_HTML.read_text(encoding="utf-8"), "html.parser")
HOME_SOUP = BeautifulSoup(HOME_HTML.read_text(encoding="utf-8"), "html.parser")
MONTH_SOUP = BeautifulSoup(MONTH_HTML.read_text(encoding="utf-8"), "html.parser")


@bp.get("/")
def root() -> str | Response:
    """Render the OPEC login page at the mock root."""
    return _render_login_page(params=_params_from_request())


@bp.get(BASE_PATH)
@bp.get(LOGIN_PATH)
def opec_login() -> str:
    """Render the login page variant selected by the optional scenario query param."""
    return _render_login_page(params=_params_from_request())


@bp.post(LOGIN_POST_PATH)
def opec_mock_login() -> Response:
    """Validate mock credentials and redirect either to the home page or error state."""
    params = _params_from_request()
    username = request.form.get("UserName", "")
    password = request.form.get("Password", "")

    if params.scenario == "error" or not username or not password:
        error_params = MockPageParams("error", params.location, params.amount, params.due_date)
        return redirect(error_params.to_url(LOGIN_PATH))

    return redirect(params.to_url(HOME_PATH))


@bp.get(HOME_PATH)
def opec_home() -> str:
    """Render the account card page with amount and months history."""
    return _render_home_page(params=_params_from_request())


@bp.get(MONTH_PATH)
def opec_month() -> str:
    """Render a single month financial operations page."""
    return _render_month_page(params=_params_from_request())


@bp.get(LOGOUT_PATH)
def opec_logout() -> Response:
    """Simulate logout by returning the browser to the login page."""
    return redirect(url_for("opec.opec_login"))


@bp.get(f"{ASSET_BASE_PATH}/<path:_asset_path>")
def opec_asset(_asset_path: str) -> Response:
    """Return a tiny placeholder payload for archived OPEC asset URLs."""
    if _asset_path.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico")):
        return Response(b"", mimetype="image/png")
    if _asset_path.endswith((".css", ".js")):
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


def _params_from_request() -> MockPageParams:
    """Build common mock params for the current OPEC request."""
    provider_data = provider_mock_data("opec")
    params = MockPageParams.from_request(
        request,
        default_location=provider_data.get("location", DEFAULT_LOCATION),
        default_amount=provider_data.get("amount", DEFAULT_AMOUNT),
        default_due_date=provider_data.get("due_date", MATCH_DUE_DATE),
    )
    params.due_date = params.due_date or MATCH_DUE_DATE
    day, month, year = params.due_date.split('-')
    params.due_date = f'{year}-{month}-{day}'
    return params


def _month_from_due_date(due_date: str | None) -> str:
    """Convert supported due-date formats into the yyyy-mm month used by OPEC history pages."""
    if due_date is None:
        return "2026-02"

    for fmt in ("%Y-%m-%d", "%d-%m-%Y"):
        try:
            parsed = datetime.strptime(due_date, fmt)
            return parsed.strftime("%Y-%m")
        except ValueError:
            continue

    return due_date[:7]



def _render_login_page(*, params: MockPageParams) -> str:
    """Prepare the captured login page HTML so Selenium can submit the mock form."""
    soup = _clone_soup(LOGIN_SOUP)
    _remove_external_scripts(soup)

    form = soup.select_one("form")
    if form is not None:
        form["method"] = "post"
        form["action"] = params.to_url(LOGIN_POST_PATH)

    summary = soup.select_one("div.validation-summary-valid, div.validation-summary-errors")
    if summary is not None and params.scenario == "error":
        summary["class"] = "validation-summary-errors"
        items = summary.select("li")
        if items:
            items[0]["style"] = ""
            items[0].string = "Nieprawidlowy login lub haslo"

    _append_helper_script(
        soup,
        """
        document.title = 'OPEC mock - login';
        document.getElementById('UserName')?.focus();
        """,
    )
    return str(soup)


def _render_home_page(*, params: MockPageParams) -> str:
    """Prepare the object card page with amount and clickable history rows."""
    soup = _clone_soup(HOME_SOUP)
    _remove_external_scripts(soup)

    _configure_logout(soup)
    _configure_location(soup, location=params.location)
    _configure_amount(soup, params=params)
    _configure_months_table(soup, params=params)

    _append_helper_script(
        soup,
        """
        document.title = 'OPEC mock - home';
        document.addEventListener('click', event => {
          const row = event.target.closest('tr.exe[data-href]');
          if (!row) {
            return;
          }
          event.preventDefault();
          event.stopPropagation();
          event.stopImmediatePropagation();
          window.location.assign(row.dataset.href);
        }, true);
        document.addEventListener('keydown', event => {
          const row = event.target.closest('tr.exe[data-href]');
          if (!row) {
            return;
          }
          if (event.key !== 'Enter' && event.key !== ' ') {
            return;
          }
          event.preventDefault();
          event.stopPropagation();
          event.stopImmediatePropagation();
          window.location.assign(row.dataset.href);
        }, true);
        document.querySelectorAll('tr.exe[data-href]').forEach(row => {
          const navigate = event => {
            event.preventDefault();
            event.stopPropagation();
            event.stopImmediatePropagation();
            window.location.assign(row.dataset.href);
          };
          row.addEventListener('click', navigate);
          row.addEventListener('keydown', event => {
            if (event.key === 'Enter' || event.key === ' ') {
              navigate(event);
            }
          });
        });
        """,
    )
    return str(soup)


def _render_month_page(*, params: MockPageParams) -> str:
    """Prepare the month details page with a payments table matching the provider selectors."""
    soup = _clone_soup(MONTH_SOUP)
    _remove_external_scripts(soup)

    _configure_logout(soup)
    _configure_location(soup, location=params.location)
    _configure_month_details(soup, params=params)

    _append_helper_script(
        soup,
        """
        document.title = 'OPEC mock - month';
        """,
    )
    return str(soup)


def _configure_logout(soup: BeautifulSoup) -> None:
    """Turn the archived logout control into a simple local redirect."""
    logout_item = soup.find(lambda tag: isinstance(tag, Tag) and "Wyloguj" in " ".join(tag.stripped_strings))
    if isinstance(logout_item, Tag):
        logout_item["onclick"] = f"window.location.assign('{LOGOUT_PATH}');"
        logout_item["role"] = "button"
        logout_item["tabindex"] = "0"


def _configure_location(soup: BeautifulSoup, *, location: str | None) -> None:
    """Expose the selected location in the object card header."""
    if location is None:
        return
    header = soup.find(string=lambda text: isinstance(text, str) and "Karta obiektu" in text)
    if header is None or not isinstance(header.parent, Tag):
        return
    location_tag = soup.new_tag("small")
    location_tag.string = f" {location}"
    header.parent.append(location_tag)


def _configure_amount(soup: BeautifulSoup, *, params: MockPageParams) -> None:
    """Adjust the total amount block for success and zero-balance scenarios."""
    amount = soup.select_one("sh-blok > div:nth-of-type(2) div.shh-flex-row > span.shf-s30")
    if amount is None:
        return
    amount.string = "0,00" if params.scenario == "no_overdue" else (params.amount or DEFAULT_AMOUNT)


def _configure_months_table(soup: BeautifulSoup, *, params: MockPageParams) -> None:
    """Keep the financial history table present and make month rows navigate to mock month details."""
    rows = soup.select("h2 + p + table.sh-table tbody tr.exe")
    if not rows:
        return

    match_month = _month_from_due_date(params.due_date)

    if params.scenario != "timeout":
        first_row = rows[0]
        month_cell = first_row.select_one('td[data-label="Miesiąc"]')
        amount_cell = first_row.select_one('td[data-label="Obciążenia"]')
        payment_cell = first_row.select_one('td[data-label="Wpłaty"]')
        balance_cell = first_row.select_one('td[data-label="Saldo"]')
        result_cell = first_row.select_one('td[data-label="Wynik"] small')
        amount_value = "0,00" if params.scenario == "no_overdue" else (params.amount or DEFAULT_AMOUNT).replace("\u00a0", "")

        if month_cell is not None:
            month_cell.string = match_month
        if amount_cell is not None:
            amount_cell.string = amount_value
        if payment_cell is not None:
            payment_cell.string = "0,00"
        if balance_cell is not None:
            balance_cell.string = f"-{amount_value.replace(' ', '')}" if amount_value != "0,00" else "0,00"
        if result_cell is not None:
            result_cell.string = "Do zapłaty" if amount_value != "0,00" else "Brak zadłużenia"

    for index, row in enumerate(rows):
        month_url = _month_url(params, index=index)
        row["data-href"] = month_url
        row["style"] = "cursor: pointer;"
        row["onclick"] = f"window.location.assign('{month_url}');"
        row["onkeydown"] = (
            "if (event.key === 'Enter' || event.key === ' ') "
            f"{{ window.location.assign('{month_url}'); }}"
        )

    if params.scenario == "timeout":
        amount_block = soup.select_one("sh-blok > div:nth-of-type(2)")
        if amount_block is not None:
            amount_block.decompose()

    if params.scenario == "no_overdue":
        first_row = rows[0]
        amount_cell = first_row.select_one('td[data-label="Obciążenia"]')
        if amount_cell is not None:
            amount_cell.string = "0,00"


def _configure_month_details(soup: BeautifulSoup, *, params: MockPageParams) -> None:
    """Adjust the monthly payments table to either contain a matching due date or simulate missing data."""
    match_month = _month_from_due_date(params.due_date)

    header = soup.select_one("h2")
    if header is not None:
        header.string = f"Zapisy finansowe w miesiącu {match_month}"

    table = soup.select_one("h2 + style + small + table, h2 + small + table, table.sh-table")
    if table is None:
        return

    rows = table.select("tbody tr")
    if len(rows) < 2:
        return

    charge_row = rows[-1]
    charge_date = charge_row.select_one('td[data-label="Data płatności"]')
    charge_amount = charge_row.select_one('td[data-label="Obciążenia"]')
    payment_amount = charge_row.select_one('td[data-label="Wpłaty"]')

    if charge_date is not None:
        charge_date.string = "" if params.scenario == "timeout" else (params.due_date or MATCH_DUE_DATE)
    if charge_amount is not None:
        amount = (params.amount or DEFAULT_AMOUNT).replace("\u00a0", "")
        charge_amount.string = "0,00" if params.scenario == "no_overdue" else amount
    if payment_amount is not None:
        payment_amount.string = "0,00"

    back_button = soup.find(string=lambda text: isinstance(text, str) and "Karta obiektu" in text)
    if back_button is not None and isinstance(back_button.parent, Tag):
        back_button.parent["onclick"] = "window.history.back();"


def _month_url(params: MockPageParams, *, index: int) -> str:
    """Build a month-details URL preserving current mock params."""
    base_url = params.to_url(MONTH_PATH)
    separator = "&" if "?" in base_url else "?"
    return f"{base_url}{separator}index={index}"
