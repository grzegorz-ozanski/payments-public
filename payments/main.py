"""
    Main application entry point
"""
import argparse
import ctypes
import datetime
import json
import logging
import os
import sys
from argparse import Namespace
from enum import StrEnum
from functools import cache
from typing import Sequence

from str_to_bool import str_to_bool

from payments import providers
from browser import BrowserOptions, setup_logging
from payments.lookuplist import LookupList
from payments.payments import PaymentsManager, Payment

log = setup_logging(__name__)


class DebugFlags(StrEnum):
    """
    Application debugging flags
    """
    BROWSER_PROFILE = 'bp'
    MULTIMEDIA_LOGIN = 'ml'
    MULTIMEDIA_PROFILE = 'mp'


@cache
def is_debugger_active() -> bool:
    """
    Return True if a debugger is currently attached.
    """
    return sys.gettrace() is not None or 'VSCODE_DEBUGPY_ADAPTER_ENDPOINTS' in os.environ


def is_elevated() -> bool:
    """
    Returns True if current process has admin/root privileges.
    Cross-platform:
      - Windows: checks token membership in Administrators group.
      - POSIX: checks effective UID == 0.
    """
    if sys.platform == "win32":
        try:
            # noinspection PyUnresolvedReferences
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError, ValueError, TypeError, ctypes.ArgumentError):
            # Conservative fallback: if we can't tell, assume not elevated
            return False
    else:
        # Linux/macOS/*BSD
        geteuid = getattr(os, "geteuid", None)
        if geteuid is None:
            # Very unusual POSIX env without geteuid; fallback to uid if available
            getuid = getattr(os, "getuid", None)
            return bool(getuid and getuid() == 0)
        return bool(geteuid() == 0)


def parse_args() -> Namespace:
    """
    Parses command-line arguments and returns a Namespace object containing
    the parsed arguments and their values.
    """

    parser = argparse.ArgumentParser(
        description=(
            "Automatically collects payment information from supported providers' web portals "
            "using browser automation (Selenium). Supports headless mode, trace logging, "
            "and output to file."
        ),
        prog="python -m payments",
        formatter_class=argparse.RawTextHelpFormatter
    )

    parser.add_argument('-c', '--clear-profile-on-exit', default=False, action='store_true',
                        help='Clear browser user profile on exit')
    parser.add_argument('-l', '--headless', default=None, type=str_to_bool,
                        help='Toggle headless browser mode (default: auto)')
    parser.add_argument('-d', '--debug',
                        help='Comma-separated list of debug flags (implicates verbose mode)'
                             f'({DebugFlags.BROWSER_PROFILE}: browser profile creation debugging, '
                             f'{DebugFlags.MULTIMEDIA_LOGIN}: Multimedia provider login debugging)'
                             f'{DebugFlags.MULTIMEDIA_PROFILE}: Use persistent profile for Multimedia provider)')
    parser.add_argument('-j', '--json',
                        help='Write retrieved payments to JSON file (UTF-8)')
    parser.add_argument('-J', '--print-json', default=False, action='store_true',
                        help='Print retrieved payments in JSON format to console')
    parser.add_argument('-L', '--list-providers', default=False, action='store_true',
                        help='Lists available providers')
    parser.add_argument('-o', '--output',
                        help='Write retrieved payments to output file (UTF-8)')
    parser.add_argument('-p', '--provider', default='',
                        help=f'Run for selected providers only\nAvailable providers: {providers.all_lower()}')
    parser.add_argument('--persistent-profile-dir', default='',
                        help='Persisten browser profile directory location (default: user temp directory)')
    parser.add_argument('-t', '--trace', default=False, action='store_true',
                        help='Enable trace logging for browser actions')
    parser.add_argument('-r', '--reverse', default=False, action='store_true',
                        help='Sort in reverse order')
    parser.add_argument('-s', '--sort', default=None,
                        help='Sort payments by the provided key', choices=Payment.SORT_KEYS)
    parser.add_argument('-f', '--filter', default=None,
                        help=f'Filter (<=, <, =, !=, >, >=) by provided keys {Payment.SORT_KEYS}')
    parser.add_argument('-v', '--verbose', default=False, action='store_true',
                        help='Enable verbose mode (show debug logs)')
    parser.add_argument('--chrome-path',
                        help='Use provided Chrome binary instead of automatically downloading')

    args = parser.parse_args()
    if args.debug:
        args.verbose = True
        for flag in [f.strip() for f in args.debug.split(',')]:
            if flag == DebugFlags.BROWSER_PROFILE:
                os.environ['BROWSER_DEBUG_PROFILE'] = '1'
            elif flag == DebugFlags.MULTIMEDIA_LOGIN:
                os.environ['PAYMENTS_DEBUG_MULTIMEDIA_LOGIN'] = '1'
            elif flag == DebugFlags.MULTIMEDIA_PROFILE:
                os.environ['PAYMENTS_DEBUG_MULTIMEDIA_PERSISTENT_PROFILE'] = '1'
            else:
                log.error('Unrecognized debug flag: %s', flag)
                parser.print_help()
                exit(1)

    return args


def load_providers_config(config_path: Path = DEFAULT_PROVIDERS_CONFIG) -> ProvidersConfig:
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
            if not isinstance(entry_locations, list) or not all(isinstance(location, str) for location in entry_locations):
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


def load_providers_list(config_path: Path = DEFAULT_PROVIDERS_CONFIG) -> LookupList[providers.Provider]:
    """
    Build providers list from JSON configuration.
    """
    config = load_providers_config(config_path)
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

    def resolve_location(value: object) -> str:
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
                str(amount): resolve_location(location)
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
                multi_location_factory(*[resolve_location(location) for location in entry_locations])
            )
            continue

        if 'location' in entry:
            single_location_factory = single_location_factories.get(provider_name)
            if single_location_factory is None:
                raise RuntimeError(f'Provider "{name}" does not support single location config in {config_path}')
            resolved_providers.append(single_location_factory(resolve_location(entry['location'])))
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
    return load_providers_list(config_path)


def print_available_provider_names(config_path: Path = DEFAULT_PROVIDERS_CONFIG) -> None:
    """
    Print configured provider names.
    """
    for provider in load_providers_config(config_path)['providers']:
        if isinstance(provider, dict) and isinstance(provider.get('name'), str):
            print(provider['name'])


def main() -> int:
    """
    This function serves as the main entry point for the application. It initializes
    the runtime environment, parses command-line arguments, configures logging and
    debugging settings, processes payment collections via specified providers, and
    outputs the results to either the console or a file if an output file is specified.
    The execution is tracked for timing and provides feedback throughout its workflow.

    :return: exit code
    """
    if os.getenv('RUNNER_VERSION') and is_elevated():
        raise SystemExit('Covardly refusing to run with elevated privileges (admin/root)'
                         ' in GitHub runner environment')
    args = parse_args()
    if args.list_providers:
        print_available_provider_names()
        return 0

    begin_time = datetime.datetime.now()
    print(f'Starting at {datetime.datetime.now()}')

    args = parse_args()

    # If -v/--verbose argument was provided, use it to toggle verbosity;
    # otherwise, be turn verbosity on when running under the debugger, and off when otherwise
    verbose = args.verbose if args.verbose else is_debugger_active()

    # Turn off logging if verbosity is off
    if not verbose:
        logging.disable(logging.CRITICAL)

    log.debug('Called with arguments: %s', args)
    # If -l/--headless argument was provided, use it to set headless mode on/off;
    # otherwise, use headed browser when running under the debugger and headless one when otherwise
    headless = args.headless if args.headless is not None else not is_debugger_active()

    def browser_options() -> BrowserOptions:
        """
        Browser options factory
        """
        return BrowserOptions(__file__,
                              headless,
                              args.trace,
                              args.chrome_path,
                              not args.clear_profile_on_exit,
                              args.persistent_profile_dir,
                              renderer_timeout=30)

    if args.trace and not verbose:
        print('ℹ️ Trace enabled, but verbose mode is off — no logs will be shown on console')

    hodowlana = 'Hodowlana'
    bryla = 'Bryla'
    sezamowa = 'Sezamowa'

    providers_list = LookupList[providers.Provider](
        providers.Pgnig(sezamowa),
        providers.Energa(hodowlana, bryla, sezamowa),
        providers.Actum(hodowlana),
        providers.Multimedia({'90': hodowlana, '77': sezamowa}),
        providers.Pewik(sezamowa),
        providers.Opec(sezamowa),
        providers.Nordhome(bryla),
        providers.Vectra(sezamowa)
    )

    selected_providers: providers.Provider | Sequence[providers.Provider]
    if args_provider := args.provider.lower():
        selected_providers = providers_list[args_provider]
        if not selected_providers:
            print(f'ERROR: No providers can be found for provided argument "{args_provider}"')
    else:
        selected_providers = providers_list['']
    payments = PaymentsManager(selected_providers)
    output = payments.collect(browser_options)
    if args.sort:
        output = output.sort(args.sort, args.reverse)
    if args.filter:
        output = output.where(args.filter)
    print(output)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as stream:
            print(output, file=stream)
    if args.json or args.print_json:
        indent = 2
        ensure_ascii = False
        if args.print_json:
            print(json.dumps(output.json(), indent=indent, ensure_ascii=ensure_ascii))
        if args.json:
            with open(args.json, 'w', encoding='utf-8') as stream:
                json.dump(output.json(), stream, indent=indent, ensure_ascii=ensure_ascii)

    end_time = datetime.datetime.now()
    print('Finished at %s' % end_time)
    print('Took %s ' % (end_time - begin_time))
    return 0


if __name__ == '__main__':
    main()
