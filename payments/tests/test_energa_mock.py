"""Tests keeping the Energa mock aligned with provider selectors."""

from bs4 import BeautifulSoup, Tag

from mockserver.providers.common import MockPageParams
# noinspection PyProtectedMember
from mockserver.providers.energa.energa import _render_dashboard_page, _render_invoices_page, ACCOUNTS


def test_dashboard_contains_accounts_list_label_expected_by_provider() -> None:
    page = _render_dashboard_page(ACCOUNTS[0], params=MockPageParams())
    soup = BeautifulSoup(page, "html.parser")

    labels = [span for span in soup.find_all("span") if "Lista kont" in span.get_text()]

    assert labels
    parent = labels[0].parent
    assert isinstance(parent, Tag)
    assert parent.name == "button"


def test_all_paid_message_matches_provider_dom_structure() -> None:
    params = MockPageParams(scenario="no_overdue")
    page = _render_invoices_page(ACCOUNTS[0], params=params)
    soup = BeautifulSoup(page, "html.parser")

    form = soup.select_one("form[novalidate]")

    assert isinstance(form, Tag)
    assert form.select_one(":scope > div > p > strong") is not None
