"""
    Application configuration
"""
import json
from pathlib import Path
from typing import Callable, TypedDict, TypeAlias

from payments import providers
from payments.lookuplist import LookupList
from browser import setup_logging

DEFAULT_PROVIDERS_CONFIG = Path(__file__).with_name('providers_config.json')

log = setup_logging(__name__)

class ProviderConfigEntry(TypedDict, total=False):
    """
    Single provider entry loaded from JSON config.
    """
    name: str
    location: str
    locations: list[str]
    accounts: dict[str, str]


class ProvidersConfig(TypedDict):
    """
    Providers configuration loaded from JSON config.
    """
    locations: dict[str, str]
    providers: list[ProviderConfigEntry]


SingleLocationFactory: TypeAlias = Callable[[str], providers.Provider]
MultiLocationFactory: TypeAlias = Callable[..., providers.Provider]
AccountsFactory: TypeAlias = Callable[[dict[str, str]], providers.Provider]


def _load_providers_config(config_path: Path = DEFAULT_PROVIDERS_CONFIG) -> ProvidersConfig:
    """
    Load providers configuration from JSON file.
    """
    with open(config_path, encoding='utf-8') as stream:
        loaded: object = json.load(stream)
    if not isinstance(loaded, dict):
        raise RuntimeError(f'Invalid providers config format in {config_path}')

    locations = loaded.get('locations')
    providers_list = loaded.get('providers')
    if not isinstance(locations, dict):
        raise RuntimeError(f'Invalid "locations" section in {config_path}')
    if not isinstance(providers_list, list):
        raise RuntimeError(f'Invalid "providers" section in {config_path}')

    normalized_locations: dict[str, str] = {}
    for key, value in locations.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise RuntimeError(f'Invalid location mapping in {config_path}: {key!r} -> {value!r}')
        normalized_locations[key] = value

    normalized_providers: list[ProviderConfigEntry] = []
    for entry in providers_list:
        if not isinstance(entry, dict):
            raise RuntimeError(f'Invalid provider entry in {config_path}: {entry!r}')

        normalized_entry: ProviderConfigEntry = {}

        name = entry.get('name')
        if not isinstance(name, str):
            raise RuntimeError(f'Invalid provider name in {config_path}: {name!r}')
        normalized_entry['name'] = name

        if 'location' in entry:
            location = entry.get('location')
            if not isinstance(location, str):
                raise RuntimeError(f'Invalid provider location in {config_path}: {location!r}')
            normalized_entry['location'] = location

        if 'locations' in entry:
            entry_locations = entry.get('locations')
            if not isinstance(entry_locations, list) or not all(
                    isinstance(location, str) for location in entry_locations):
                raise RuntimeError(f'Invalid provider locations in {config_path}: {entry_locations!r}')
            normalized_entry['locations'] = entry_locations

        if 'accounts' in entry:
            accounts = entry.get('accounts')
            if not isinstance(accounts, dict):
                raise RuntimeError(f'Invalid provider accounts in {config_path}: {accounts!r}')
            normalized_accounts: dict[str, str] = {}
            for key, value in accounts.items():
                if not isinstance(key, str) or not isinstance(value, str):
                    raise RuntimeError(f'Invalid provider account mapping in {config_path}: {key!r} -> {value!r}')
                normalized_accounts[key] = value
            normalized_entry['accounts'] = normalized_accounts

        normalized_providers.append(normalized_entry)

    return {
        'locations': normalized_locations,
        'providers': normalized_providers,
    }


def _build_providers_list(config_path: Path = DEFAULT_PROVIDERS_CONFIG) -> LookupList[providers.Provider]:
    """
    Build providers list from JSON configuration.
    """
    config = _load_providers_config(config_path)
    locations = config.get('locations', {})
    if not isinstance(locations, dict):
        raise RuntimeError(f'Invalid "locations" section in {config_path}')

    provider_entries = config.get('providers', [])
    if not isinstance(provider_entries, list):
        raise RuntimeError(f'Invalid "providers" section in {config_path}')

    single_location_factories: dict[str, SingleLocationFactory] = {
        'actum': providers.Actum,
        'nordhome': providers.Nordhome,
    }
    multi_location_factories: dict[str, MultiLocationFactory] = {
        'pgnig': providers.Pgnig,
        'energa': providers.Energa,
        'pewik': providers.Pewik,
        'opec': providers.Opec,
        'vectra': providers.Vectra,
    }
    accounts_factories: dict[str, AccountsFactory] = {
        'multimedia': providers.Multimedia,
    }

    def _resolve_location(value: object) -> str:
        """
        Resolves location
        :param value:
        :return:
        """
        if not isinstance(value, str):
            raise RuntimeError(f'Invalid location value in {config_path}: {value!r}')
        alias = locations.get(value, value)
        if not isinstance(alias, str):
            raise RuntimeError(f'Invalid location alias "{value}" in {config_path}')
        return alias

    resolved_providers: list[providers.Provider] = []
    for entry in provider_entries:
        if not isinstance(entry, dict):
            raise RuntimeError(f'Invalid provider entry in {config_path}: {entry!r}')

        name = entry.get('name', '')
        if not isinstance(name, str):
            raise RuntimeError(f'Invalid provider name in {config_path}: {name!r}')

        provider_name = name.lower()
        if provider_name not in single_location_factories \
                and provider_name not in multi_location_factories \
                and provider_name not in accounts_factories:
            raise RuntimeError(f'Unsupported provider "{name}" in {config_path}')

        if 'accounts' in entry:
            accounts = entry['accounts']
            if not isinstance(accounts, dict):
                raise RuntimeError(f'Invalid accounts for provider "{name}" in {config_path}')
            accounts_factory = accounts_factories.get(provider_name)
            if accounts_factory is None:
                raise RuntimeError(f'Provider "{name}" does not support accounts config in {config_path}')
            resolved_accounts = {
                str(amount): _resolve_location(location)
                for amount, location in accounts.items()
            }
            resolved_providers.append(accounts_factory(resolved_accounts))
            continue

        if 'locations' in entry:
            entry_locations = entry['locations']
            if not isinstance(entry_locations, list):
                raise RuntimeError(f'Invalid locations for provider "{name}" in {config_path}')
            multi_location_factory = multi_location_factories.get(provider_name)
            if multi_location_factory is None:
                raise RuntimeError(f'Provider "{name}" does not support locations config in {config_path}')
            resolved_providers.append(
                multi_location_factory(*[_resolve_location(location) for location in entry_locations])
            )
            continue

        if 'location' in entry:
            single_location_factory = single_location_factories.get(provider_name)
            if single_location_factory is None:
                raise RuntimeError(f'Provider "{name}" does not support single location config in {config_path}')
            resolved_providers.append(single_location_factory(_resolve_location(entry['location'])))
            continue

        raise RuntimeError(f'Provider "{name}" has no supported location config in {config_path}')

    return LookupList[providers.Provider](*resolved_providers)


def _print_output_files_hint(selected_config: Path) -> None:
    """
    Debug helper to log the active providers config path.
    """
    log.debug('Using providers config: %s', selected_config)


def get_providers_list(config_path: Path = DEFAULT_PROVIDERS_CONFIG) -> LookupList[providers.Provider]:
    """
    Wrapper kept separate to simplify patching in tests.
    """
    _print_output_files_hint(config_path)
    return _build_providers_list(config_path)


def print_available_provider_names(config_path: Path = DEFAULT_PROVIDERS_CONFIG) -> None:
    """
    Print configured provider names.
    """
    for provider in _load_providers_config(config_path)['providers']:
        provider_name = provider.get('name')
        if isinstance(provider_name, str):
            print(provider_name)
