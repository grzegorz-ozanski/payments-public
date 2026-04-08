"""Shared helpers for mock provider request parameters."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlencode

from bs4 import BeautifulSoup
from flask import Request
from werkzeug.wrappers import Response

DEFAULT_MOCK_DATA_CONFIG = Path(__file__).with_name("mock_data.json")


class MockProviderData(TypedDict, total=False):
    """Provider-specific defaults loaded from mock data JSON."""

    location: str
    amount: str
    due_date: str


class MockInvoiceData(TypedDict):
    """Single invoice entry for providers that expose multiple payments."""

    amount: str
    location: str
    due_date: str


class MockListProviderData(MockProviderData, total=False):
    """Provider-specific defaults with optional invoice list."""

    invoices: list[MockInvoiceData]


@dataclass
class MockPageParams:
    """Common query parameters supported by mock provider pages."""

    scenario: str = "ok"
    location: str | None = None
    amount: str | None = None
    due_date: str | None = None

    @classmethod
    def from_request(
        cls,
        request: Request,
        *,
        default_scenario: str = "ok",
        default_location: str | None = None,
        default_amount: str | None = None,
        default_due_date: str | None = None,
    ) -> MockPageParams:
        """Build query params from request args, falling back to provided defaults."""
        return cls(
            scenario=request.args.get("scenario", default_scenario),
            location=request.args.get("location", default_location),
            amount=request.args.get("amount", default_amount),
            due_date=request.args.get("due_date", default_due_date),
        )

    def to_url(self, path: str) -> str:
        """Build a URL preserving currently active mock query parameters."""
        query_params = {
            key: value
            for key, value in {
                "scenario": self.scenario,
                "location": self.location,
                "amount": self.amount,
                "due_date": self.due_date,
            }.items()
            if value is not None
        }
        if not query_params:
            return path
        return f"{path}?{urlencode(query_params)}"


def _load_mock_data(config_path: Path = DEFAULT_MOCK_DATA_CONFIG) -> dict[str, MockListProviderData]:
    """Load per-provider defaults from JSON file, or return empty config when absent."""
    if not config_path.exists():
        return {}

    with open(config_path, encoding="utf-8") as stream:
        loaded: object = json.load(stream)
    if not isinstance(loaded, dict):
        raise RuntimeError(f"Invalid mock data config format in {config_path}")

    normalized: dict[str, MockListProviderData] = {}
    for provider_name, provider_data in loaded.items():
        if not isinstance(provider_name, str):
            raise RuntimeError(f"Invalid provider key in {config_path}: {provider_name!r}")
        if not isinstance(provider_data, dict):
            raise RuntimeError(f"Invalid provider data in {config_path}: {provider_name!r}")

        normalized_provider_data: MockListProviderData = {}

        location = provider_data.get("location")
        if location is not None:
            if not isinstance(location, str):
                raise RuntimeError(
                    f"Invalid field 'location' for provider {provider_name!r} in {config_path}: {location!r}"
                )
            normalized_provider_data["location"] = location

        amount = provider_data.get("amount")
        if amount is not None:
            if not isinstance(amount, str):
                raise RuntimeError(
                    f"Invalid field 'amount' for provider {provider_name!r} in {config_path}: {amount!r}"
                )
            normalized_provider_data["amount"] = amount

        due_date = provider_data.get("due_date")
        if due_date is not None:
            if not isinstance(due_date, str):
                raise RuntimeError(
                    f"Invalid field 'due_date' for provider {provider_name!r} in {config_path}: {due_date!r}"
                )
            normalized_provider_data["due_date"] = due_date

        invoices = provider_data.get("invoices")
        if invoices is not None:
            if not isinstance(invoices, list):
                raise RuntimeError(
                    f"Invalid field 'invoices' for provider {provider_name!r} in {config_path}: {invoices!r}"
                )

            normalized_invoices: list[MockInvoiceData] = []
            for invoice in invoices:
                if not isinstance(invoice, dict):
                    raise RuntimeError(
                        f"Invalid invoice entry for provider {provider_name!r} in {config_path}: {invoice!r}"
                    )

                amount = invoice.get("amount")
                location = invoice.get("location")
                invoice_due_date = invoice.get("due_date")
                if not isinstance(amount, str) or not isinstance(location, str) or not isinstance(invoice_due_date, str):
                    raise RuntimeError(
                        f"Invalid invoice entry for provider {provider_name!r} in {config_path}: {invoice!r}"
                    )

                normalized_invoices.append(
                    {
                        "amount": amount,
                        "location": location,
                        "due_date": invoice_due_date,
                    }
                )

            normalized_provider_data["invoices"] = normalized_invoices

        normalized[provider_name.lower()] = normalized_provider_data

    return normalized


def provider_mock_data(
    provider_name: str,
    *,
    config_path: Path = DEFAULT_MOCK_DATA_CONFIG,
) -> MockListProviderData:
    """Return raw mock data for a provider, or an empty config when absent."""
    return _load_mock_data(config_path).get(provider_name.lower(), {})


def provider_params_from_request(
    request: Request,
    provider_name: str,
    *,
    default_scenario: str = "ok",
    default_location: str | None = None,
    default_amount: str | None = None,
    default_due_date: str | None = None,
    config_path: Path = DEFAULT_MOCK_DATA_CONFIG,
) -> MockPageParams:
    """Build page params using provider JSON defaults overridden by request args."""
    provider_defaults = _load_mock_data(config_path).get(provider_name.lower(), {})
    return MockPageParams.from_request(
        request,
        default_scenario=default_scenario,
        default_location=provider_defaults.get("location", default_location),
        default_amount=provider_defaults.get("amount", default_amount),
        default_due_date=provider_defaults.get("due_date", default_due_date),
    )

def remove_external_scripts(soup: BeautifulSoup) -> None:
    """Strip original external scripts so the archived HTML stays static inside the mock."""
    for script in soup.find_all("script", src=True):
        script.decompose()


def append_helper_script(soup: BeautifulSoup, script_content: str) -> None:
    """Append inline JavaScript used to adapt a captured page to mock-server behavior."""
    body = soup.body
    assert body is not None
    tag = soup.new_tag("script")
    tag.string = script_content
    body.append(tag)


def clone_soup(source: BeautifulSoup) -> BeautifulSoup:
    """Return a fresh soup instance to avoid mutating the shared HTML template."""
    return BeautifulSoup(str(source), "html.parser")


def format_due_date(unformatted: str) -> str:
    """ Changes due date format from DD-MM-YYYY to YYYY-MM-DD. """
    day, month, year = unformatted.split('-')
    return f'{year}-{month}-{day}'

def provider_asset(asset_path: str) -> Response:
    """ Return a mock response for an asset URL. """
    if asset_path.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico")):
        return Response(b"", mimetype="image/png")
    if asset_path.endswith((".css", ".js", ".json", ".map", ".woff", ".woff2", ".ttf")):
        return Response("", mimetype="text/plain")
    return Response("", mimetype="application/octet-stream")
