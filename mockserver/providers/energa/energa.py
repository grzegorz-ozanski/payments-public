"""Energa blueprint for the local mock portal."""

from __future__ import annotations

from pathlib import Path
from typing import cast

from bs4 import BeautifulSoup, Tag
from bs4.element import AttributeValueList
from bs4.element import NavigableString
from flask import Blueprint, redirect, request, url_for
from flask import Request
from werkzeug.wrappers import Response

from mockserver.providers.common import MockPageParams, provider_params_from_request

BASE_PATH = "/energa"
LOGIN_PATH = f"{BASE_PATH}/"
LOGIN_POST_PATH = f"{BASE_PATH}/mock-login"
ACCOUNTS_PATH = f"{BASE_PATH}/mock-accounts"
DASHBOARD_PATH = f"{BASE_PATH}/mock-dashboard"
INVOICES_PATH = f"{BASE_PATH}/mock-invoices"
LOGOUT_PATH = f"{BASE_PATH}/mock-logout"
ASSET_PREFIX = "/ss"

CONTENT_DIR = Path(__file__).resolve().parent / "content"
LOGIN_HTML = CONTENT_DIR / "login.html"
ACCOUNTS_HTML = CONTENT_DIR / "accounts.html"
INVOICES_HTML = CONTENT_DIR / "invoices.html"

bp = Blueprint("energa", __name__)

LOGIN_SOUP = BeautifulSoup(LOGIN_HTML.read_text(encoding="utf-8"), "html.parser")
ACCOUNTS_SOUP = BeautifulSoup(ACCOUNTS_HTML.read_text(encoding="utf-8"), "html.parser")
INVOICES_SOUP = BeautifulSoup(INVOICES_HTML.read_text(encoding="utf-8"), "html.parser")

ACCOUNTS = (
    {
        "id": "3838990000",
        "location": "Bryla",
        "address": "Janki Bryla 8/A/14",
        "city": "81-577 Gdynia",
        "summary": "Brak należności 0,00 PLN",
        "amount": "0,00",
        "due_date": "13.03.2026",
        "invoice_number": "3838990000/FES/00012",
    },
    {
        "id": "9429890000",
        "location": "Hodowlana",
        "address": "Hodowlana 26/2",
        "city": "81-606 Gdynia",
        "summary": "Do zapłaty 348,86 PLN",
        "amount": "348,86",
        "due_date": "24.03.2026",
        "invoice_number": "9429890000/FES/00063",
    },
    {
        "id": "5607711551",
        "location": "Sezamowa",
        "address": "Sezamowa 21",
        "city": "81-591 Gdynia",
        "summary": "Brak należności 0,00 PLN",
        "amount": "0,00",
        "due_date": "13.03.2026",
        "invoice_number": "5607711551/FES/00021",
    },
)
DEFAULT_LOCATION = ACCOUNTS[0]["location"]
DEFAULT_AMOUNT = ACCOUNTS[0]["amount"]
DEFAULT_DUE_DATE = ACCOUNTS[0]["due_date"]

def energa_parameters_from_request(
    page_request: Request,
    default_location: str = DEFAULT_LOCATION,
    default_amount: str = DEFAULT_AMOUNT,
    default_due_date: str = DEFAULT_DUE_DATE
) ->  MockPageParams:
    params = provider_params_from_request(
        page_request,
        "energa",
        default_location=default_location,
        default_amount=default_amount,
        default_due_date=default_due_date,
    )
    params.due_date = (params.due_date or default_due_date).replace('-', '.')
    return params

@bp.get(BASE_PATH)
@bp.get(LOGIN_PATH)
def energa_login() -> str:
    """Render the Energa login page for the selected scenario."""
    params = energa_parameters_from_request(request)
    return _render_login_page(params=params)


@bp.post(LOGIN_POST_PATH)
def energa_mock_login() -> Response:
    """Validate mock credentials and continue to the mocked account list."""
    params = energa_parameters_from_request(request)
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    if params.scenario == "error" or not username or not password:
        return redirect(url_for("energa.energa_login", scenario="error"))
    return redirect(params.to_url(ACCOUNTS_PATH))


@bp.get(ACCOUNTS_PATH)
def energa_accounts() -> str:
    """Render the mocked Energa account list."""
    params = energa_parameters_from_request(request)
    return _render_accounts_page(params=params)


@bp.get(DASHBOARD_PATH)
def energa_dashboard() -> str:
    """Render the mocked account dashboard used to read the balance."""
    params = energa_parameters_from_request(request)
    account = _get_account(params.location)
    return _render_dashboard_page(account, params=params)


@bp.get(INVOICES_PATH)
def energa_invoices() -> str:
    """Render the invoices view used to read due dates."""
    params = energa_parameters_from_request(request)
    account = _get_account(params.location)
    return _render_invoices_page(account, params=params)


@bp.get(LOGOUT_PATH)
def energa_logout() -> Response:
    """Return the browser to the login page."""
    return redirect(url_for("energa.energa_login"))


@bp.get(f"{ASSET_PREFIX}/<path:_asset_path>")
@bp.get(f"{BASE_PATH}{ASSET_PREFIX}/<path:_asset_path>")
def energa_asset(_asset_path: str) -> Response:
    """Return a tiny placeholder payload for archived Energa asset URLs."""
    if _asset_path.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico")):
        return Response(b"", mimetype="image/png")
    if _asset_path.endswith((".css", ".js", ".json", ".map", ".woff", ".woff2", ".ttf")):
        return Response("", mimetype="text/plain")
    return Response("", mimetype="application/octet-stream")


def _clone_soup(source: BeautifulSoup) -> BeautifulSoup:
    """Return a fresh soup instance to avoid mutating the shared HTML template."""
    return BeautifulSoup(str(source), "html.parser")


def _get_account(location: str | None) -> dict[str, str]:
    """Resolve the selected account, defaulting to the first match."""
    if location:
        for account in ACCOUNTS:
            if account["location"] == location:
                return account
    return ACCOUNTS[0]


def _remove_dynamic_content(soup: BeautifulSoup) -> None:
    """Drop archived scripts, overlays and telemetry so the mock stays static."""
    for element in soup.find_all(["script", "iframe", "noscript"]):
        element.decompose()
    for selector in (
        ".Toastify",
        ".accessibility-panel",
        ".accessibility-reading-line__bar",
        ".index-page",
        ".popup__wrapper",
        ".grecaptcha-badge",
        "#CybotCookiebotDialog",
    ):
        for element in soup.select(selector):
            element.decompose()


def _append_helper_script(soup: BeautifulSoup, script_content: str) -> None:
    """Append inline JavaScript used to adapt a captured page to mock behavior."""
    body = soup.body
    assert body is not None
    tag = soup.new_tag("script")
    tag.string = script_content
    body.append(tag)


def _rewrite_asset_paths(soup: BeautifulSoup) -> None:
    """Rewrite archived absolute asset URLs so they resolve through the mock."""
    for tag in soup.find_all(src=True):
        if not isinstance(tag, Tag):
            continue
        src = tag.get("src")
        if isinstance(src, str) and src.startswith(ASSET_PREFIX):
            tag["src"] = f"{BASE_PATH}{src}"
    for tag in soup.find_all(href=True):
        if not isinstance(tag, Tag):
            continue
        href = tag.get("href")
        if isinstance(href, str) and href.startswith(ASSET_PREFIX):
            tag["href"] = f"{BASE_PATH}{href}"


def _configure_login_form(soup: BeautifulSoup, *, params: MockPageParams) -> None:
    """Convert the captured login page into a working mock form."""
    switch_button = soup.select_one("#kc-switch-button")
    if isinstance(switch_button, Tag):
        switch_button["type"] = "button"
        switch_button["onclick"] = "document.getElementById('kc-form-login').style.opacity = '1';"

    form = soup.select_one("#kc-form-login")
    if isinstance(form, Tag):
        form["method"] = "post"
        form["action"] = params.to_url(LOGIN_POST_PATH)
        form["style"] = "opacity: 1; transform: none;"

    login_button = soup.select_one("#kc-login")
    if isinstance(login_button, Tag):
        login_button.attrs.pop("disabled", None)

    cookie_button = soup.find(id="CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll")
    if cookie_button is None:
        body = soup.body
        assert body is not None
        cookie_button = soup.new_tag(
            "button",
            attrs={
                "id": "CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll",
                "type": "button",
                "style": "position:fixed; right:16px; bottom:16px; z-index:1000;",
            },
        )
        cookie_button.string = "Akceptuj cookies"
        body.append(cookie_button)

    error_box = soup.select_one("#input-error")
    if error_box is None and isinstance(form, Tag):
        error_box = soup.new_tag("span", attrs={"id": "input-error", "class": "input-wrapper__description error"})
        form.append(error_box)
    if isinstance(error_box, Tag):
        error_box.string = "Nieprawidłowy login lub hasło" if params.scenario == "error" else ""


def _configure_user_menu(soup: BeautifulSoup) -> None:
    """Ensure the user menu is visible and exposes a working logout entry."""
    menu = soup.select_one("button.hover-submenu")
    if isinstance(menu, Tag):
        menu["aria-expanded"] = "true"

    dropdown = soup.select_one("#dropdown-menu")
    if not isinstance(dropdown, Tag):
        header = soup.select_one(".right-wrapper")
        if not isinstance(header, Tag):
            return
        dropdown = soup.new_tag("div", attrs={"class": "submenu", "role": "menu", "id": "dropdown-menu"})
        header.append(dropdown)

    logout_link = None
    for candidate in dropdown.find_all("a"):
        if "Wyloguj" in " ".join(candidate.stripped_strings):
            logout_link = candidate
            break
    if not isinstance(logout_link, Tag):
        logout_link = soup.new_tag("a", attrs={"role": "menuitem", "class": "clickable"})
        dropdown.append(logout_link)
    logout_link["href"] = LOGOUT_PATH
    logout_link.clear()
    label = soup.new_tag("span", attrs={"class": "text es-text variant-body mlm"})
    label.string = "Wyloguj się"
    logout_link.append(label)


def _configure_account_labels(soup: BeautifulSoup, *, params: MockPageParams) -> None:
    """Make account labels navigate directly to the mocked dashboard views."""
    labels = soup.select("label.radio-button__label")
    for label, account in zip(labels, ACCOUNTS, strict=False):
        account_params = MockPageParams(
            scenario=params.scenario,
            location=account["location"],
            amount=params.amount if params.location == account["location"] else account["amount"],
            due_date=params.due_date if params.location == account["location"] else account["due_date"],
        )
        label["style"] = "cursor:pointer;"
        label["onclick"] = f"window.location.href='{account_params.to_url(DASHBOARD_PATH)}'"
        label["data-location"] = account["location"]

        card = label.find_parent(class_="invoice-profile")
        if not isinstance(card, Tag):
            continue
        summary = card.select_one(".item__summary")
        if isinstance(summary, Tag):
            if params.scenario == "no_overdue":
                summary.string = "Brak należności 0,00 PLN"
            elif params.scenario == "timeout":
                summary.string = "Ładowanie danych..."
            elif params.location == account["location"] and params.amount is not None:
                summary.string = f"Do zapłaty {params.amount} PLN" if params.amount != "0,00" else "Brak należności 0,00 PLN"
            else:
                summary.string = account["summary"]


def _configure_navigation(soup: BeautifulSoup, *, params: MockPageParams, active: str) -> None:
    """Point top-level navigation controls at mock views for the selected account."""
    accounts_button = None
    for button in soup.find_all(["button", "a"]):
        if "LISTA KONT" in " ".join(button.stripped_strings):
            accounts_button = button
            break
    if isinstance(accounts_button, Tag):
        accounts_button.name = "button"
        accounts_button["type"] = "button"
        accounts_button["data-href"] = params.to_url(ACCOUNTS_PATH)
        accounts_button["data-linked"] = "true"
        accounts_button["style"] = "cursor:pointer;"
        accounts_button.attrs.pop("href", None)
        accounts_button.attrs.pop("role", None)
        accounts_button["onclick"] = "window.location.href=this.dataset.href;"

    dashboard_link = soup.select_one("#main-tab-dashboard")
    if isinstance(dashboard_link, Tag):
        dashboard_link["href"] = params.to_url(DASHBOARD_PATH)
        dashboard_link["aria-selected"] = "true" if active == "dashboard" else "false"
        _set_tab_active_state(dashboard_link, active == "dashboard")

    invoices_link = soup.select_one("#main-tab-payments-unpaid")
    if isinstance(invoices_link, Tag):
        invoices_link["href"] = params.to_url(INVOICES_PATH)
        invoices_link["aria-selected"] = "true" if active == "invoices" else "false"
        _set_tab_active_state(invoices_link, active == "invoices")

    invoices_subtab = soup.select_one("#tab-payments-unpaid")
    if isinstance(invoices_subtab, Tag):
        invoices_subtab["href"] = params.to_url(INVOICES_PATH)
        invoices_subtab["aria-selected"] = "true" if active == "invoices" else "false"
        _set_tab_active_state(invoices_subtab, active == "invoices")


def _set_tab_active_state(tab: Tag, is_active: bool) -> None:
    """Keep tab classes aligned with the selected state from the captured page."""
    class_attr = tab.get("class")
    if isinstance(class_attr, str):
        classes = class_attr.split()
    elif class_attr is None:
        classes = []
    else:
        classes = list(class_attr)
    if is_active and "active" not in classes:
        classes.append("active")
    if not is_active:
        classes = [class_name for class_name in classes if class_name != "active"]
    if classes:
        tab["class"] = cast(AttributeValueList, classes)


def _set_location_header(soup: BeautifulSoup, account: dict[str, str]) -> None:
    """Update the account header shown above tabs."""
    location_span = soup.select_one(".text.es-text.variant-body-bold.mlxs.mrm")
    if isinstance(location_span, Tag):
        location_span.clear()
        location_span.append(f"licznik {account['address']} ")
        location_span.append(soup.new_tag("span", attrs={"class": "break"}))
        location_span.append(account["city"])

    label_span = soup.find(string=lambda text: isinstance(text, str) and "Konto fakturowe" in text)
    if label_span is not None and label_span.parent is not None:
        label_span.replace_with(NavigableString(f"Konto fakturowe {account['id']}:"))


def _configure_amount(soup: BeautifulSoup, *, amount: str) -> None:
    """Ensure the dashboard exposes the balance selector expected by the provider."""
    amount_box = soup.select_one(".h1.text.es-text.variant-balance")
    if not isinstance(amount_box, Tag):
        container = soup.select_one("#page-content")
        if not isinstance(container, Tag):
            return
        amount_box = soup.new_tag("span", attrs={"class": "h1 text es-text variant-balance"})
        container.insert(0, amount_box)
    amount_box.string = amount if amount.endswith("zł") else f"{amount} zł"


def _configure_invoices_table(soup: BeautifulSoup, *, account: dict[str, str], params: MockPageParams) -> None:
    """Adjust the unpaid-invoices view to either show a due date or the all-paid state."""
    form = soup.select_one("form[novalidate]")
    if not isinstance(form, Tag):
        return

    for strong in form.select("strong"):
        if "wszystkie" in " ".join(strong.stripped_strings).lower():
            strong.decompose()

    table = form.select_one("table.side-by-side__table")
    if isinstance(table, Tag):
        if params.scenario == "no_overdue":
            table.decompose()
        else:
            due_cell = table.select_one('td[data-headerlabel="Termin płatności"] span')
            if isinstance(due_cell, Tag):
                due_cell.string = params.due_date or account["due_date"]
            invoice_no = table.select_one('td[data-headerlabel="Numer faktury"]')
            if isinstance(invoice_no, Tag):
                invoice_no.string = account["invoice_number"]
            invoice_amount = table.select_one('td[data-headerlabel="Kwota faktury"]')
            if isinstance(invoice_amount, Tag):
                invoice_amount.string = params.amount if (params.amount and params.amount.endswith("zł")) else f"{params.amount or account['amount']} zł"
            amount_due = table.select_one('td[data-headerlabel="Kwota do zapłaty"]')
            if isinstance(amount_due, Tag):
                amount_due.string = params.amount if (params.amount and params.amount.endswith("zł")) else f"{params.amount or account['amount']} zł"

    pay_button = form.select_one("button.button.primary")
    if isinstance(pay_button, Tag):
        if params.scenario == "no_overdue":
            pay_button.decompose()
        else:
            pay_button.string = "Zapłać teraz"

    if params.scenario == "no_overdue":
        info_box = soup.new_tag("div")
        row = soup.new_tag("div")
        text = soup.new_tag("p")
        strong = soup.new_tag("strong")
        strong.string = "Wszystkie faktury zostały opłacone"
        text.append(strong)
        row.append(text)
        info_box.append(row)
        form.clear()
        form.append(info_box)


def _render_login_page(*, params: MockPageParams) -> str:
    """Prepare the captured Energa login page for mock use."""
    soup = _clone_soup(LOGIN_SOUP)
    _remove_dynamic_content(soup)
    _rewrite_asset_paths(soup)
    _configure_login_form(soup, params=params)
    _append_helper_script(
        soup,
        """
        document.title = 'Energa mock - login';
        document.getElementById('username')?.focus();
        document.getElementById('CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll')?.addEventListener('click', event => {
          event.preventDefault();
          event.currentTarget.remove();
        });
        """,
    )
    return str(soup)


def _render_accounts_page(*, params: MockPageParams) -> str:
    """Prepare the captured account list page with mock navigation."""
    soup = _clone_soup(ACCOUNTS_SOUP)
    _remove_dynamic_content(soup)
    _rewrite_asset_paths(soup)
    _configure_user_menu(soup)
    if params.scenario != "timeout":
        _configure_account_labels(soup, params=params)
    else:
        for label in soup.select("label.radio-button__label"):
            label.decompose()
    _append_helper_script(soup, "document.title = 'Energa mock - accounts';")
    return str(soup)


def _render_dashboard_page(account: dict[str, str], *, params: MockPageParams) -> str:
    """Prepare the account dashboard page used to read the total balance."""
    soup = _clone_soup(INVOICES_SOUP)
    _remove_dynamic_content(soup)
    _rewrite_asset_paths(soup)
    _configure_user_menu(soup)
    _set_location_header(soup, account)
    _configure_navigation(soup, params=params, active="dashboard")
    _configure_amount(soup, amount="0,00" if params.scenario == "no_overdue" else (params.amount or account["amount"]))
    _append_helper_script(soup, "document.title = 'Energa mock - dashboard';")
    return str(soup)


def _render_invoices_page(account: dict[str, str], *, params: MockPageParams) -> str:
    """Prepare the captured invoices page with mock data for the selected account."""
    soup = _clone_soup(INVOICES_SOUP)
    _remove_dynamic_content(soup)
    _rewrite_asset_paths(soup)
    _configure_user_menu(soup)
    _set_location_header(soup, account)
    _configure_navigation(soup, params=params, active="invoices")
    _configure_amount(soup, amount="0,00" if params.scenario == "no_overdue" else (params.amount or account["amount"]))
    _configure_invoices_table(soup, account=account, params=params)
    _append_helper_script(soup, "document.title = 'Energa mock - invoices';")
    return str(soup)
