"""
    Common function for mocks of IOK-based pages
"""
from flask import redirect, request
from werkzeug.wrappers import Response
from mockserver.providers.common import (MockPageParams, append_helper_script, clone_soup, remove_external_scripts)

from typing import Protocol
from bs4 import BeautifulSoup


class LocationFactory(Protocol):
    """Factory that creates mock locations."""
    def __call__(self, soup: BeautifulSoup, *, location: str | None) -> None: ...

class AmountAndDueDateFactory(Protocol):
    """Factory that creates mock amount and due-date values."""
    def __call__(self, soup: BeautifulSoup, *, amount: str | None, due_date: str | None) -> None: ...

def iok_login(params: MockPageParams, login_path: str, home_path: str) -> Response:
    """ Render IOK based provider mock login page """
    username = request.form.get("nazwaUzytkownika", "")
    password = request.form.get("haslo", "")

    if params.scenario == "error":
        error_params = MockPageParams("error", params.location, params.amount, params.due_date)
        return redirect(f"{error_params.to_url(login_path)}#mainbox")

    if not username or not password:
        error_params = MockPageParams("error", params.location, params.amount, params.due_date)
        return redirect(f"{error_params.to_url(login_path)}#mainbox")

    return redirect(params.to_url(home_path))


def iok_render_login_page(*, params: MockPageParams, login_soup: BeautifulSoup, base_path: str) -> str:
    """Prepare the captured login page HTML so Selenium can submit the mock form."""
    soup = clone_soup(login_soup)
    remove_external_scripts(soup)

    form = soup.select_one("form.login-form")
    if form is not None:
        form["method"] = "post"
        form["action"] = params.to_url(f"{base_path}/mock-login")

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

    append_helper_script(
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

def iok_render_home_page(*,
                         params: MockPageParams,
                         payments_soup: BeautifulSoup,
                         base_path: str,
                         location_factory: LocationFactory,
                         amount_and_due_date_factory: AmountAndDueDateFactory) -> BeautifulSoup:
    """Prepare the captured home page HTML and inject scenario-specific payment states."""
    soup = clone_soup(payments_soup)
    remove_external_scripts(soup)

    logout_button = soup.select_one("button.wcag.bg.navTxtColor")
    if logout_button is not None:
        logout_button["type"] = "button"
        logout_button["onclick"] = f"window.location.assign('{base_path}/mock-logout');"

    location_factory(soup, location=params.location)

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
        amount_and_due_date_factory(soup, amount=params.amount, due_date=params.due_date)

    return soup
