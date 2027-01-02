# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Pluggable module registry for DocketHall."""
from dataclasses import dataclass, field
import logging
import re
from collections.abc import Callable, Iterable
from typing import NamedTuple

from fastapi import APIRouter
from psycopg.types.json import Jsonb
from psycopg_pool import PoolClosed, PoolTimeout

from ..env import settings as env_settings
from ..auth.config import is_demo_mode
from ..db import pool
from ..refusals import Busy, NotFound
from ..schema_changes.migration import Folded
from ..limits import rate_limit
from ..schema_changes import migration
from .module_parts import (
    Account,
    Alerts,
    AssistantTool,
    BackupTable,
    Billing,
    Feature,
    Files,
    Jobs,
    NavGroup,
    Permission,
    PublicSite,
    ReadableCopy,
    RetentionRule,
    StoredPdfKind,
    TableLink,
)
from .offers import Offer
from .payable import BilledAccounts, BillKind, PayableKind
from ..db.request_memory import once
from ..db.rows import Conn
from ..site_settings.queries import hidden_home_cards

logger = logging.getLogger(__name__)


@dataclass(kw_only=True)
class CivicModule:
    """One feature a city can turn off, and everything it adds to the shared parts of the app.

    Shared code asks for these lists and never names a module.
    """

    id: str
    name: str
    description: str
    # The order of the menus and the Modules screen, lowest first.
    position: int = 1000
    # Made for particular cities. A city neither has it nor sees it on its Modules screen until it is given
    # to that city with ``python -m app.city_modules``.
    city_only: bool = False
    # False for one that a city switches on when it wants it. A demo site shows everything.
    starts_on: bool = True
    # The starting sets of modules that include it (``MODULE_PRESETS``), with its switches in each.
    presets: dict[str, dict[str, bool]] = field(default_factory=dict)

    routers: list[APIRouter] = field(default_factory=list)
    # The CREATE TABLE statements for its own tables. They may refer to each other and to shared tables such as
    # ``users``. A reference to another module's table goes in ``table_links``. Never change them once they have been
    # released: add a migration.
    tables: str = ""
    table_links: tuple[TableLink, ...] = ()
    # Adds the rows a city starts with, such as settings and templates. Run once, after the tables are made.
    add_defaults: Callable[[Conn], None] | None = None
    # Adds sample records to a demo site, at each start, where there are none.
    add_demo_data: Callable[[Conn], None] | None = None
    # Changes to the module's own tables, numbered from "0001", or after those in ``folded``. They run in every
    # city, whether or not it has the module, after those in migrations.py. Never change one that has been released: add
    # another.
    migrations: tuple[migration.Migration, ...] = ()
    # Those that are now part of ``tables`` instead. See docs/RELEASE_PROCESS.md.
    folded: tuple[Folded, ...] = ()
    backup_tables: list[BackupTable] = field(default_factory=list)
    readable_copy: ReadableCopy | None = None
    retention: list[RetentionRule] = field(default_factory=list)

    permissions: list[Permission] = field(default_factory=list)
    # Switches inside the module.
    features: list[Feature] = field(default_factory=list)
    # The menus of the staff workspace.
    nav_groups: list[NavGroup] = field(default_factory=list)
    # (method, address, requests, seconds) for each visitor, and for everything below the address. "*" is any one part,
    # such as an id, "a|b" either of two, and "$" at the end leaves out what is below. The first that fits counts.
    rate_limits: list[tuple[str, str, int, int]] = field(default_factory=list)
    # (address pattern, bytes) for uploads that need no account, allowing for the form around the file.
    public_uploads: list[tuple[str, int]] = field(default_factory=list)
    # ("PATCH /address pattern", bytes) for screens where staff save more text than the usual limit of a body.
    long_texts: list[tuple[str, int]] = field(default_factory=list)

    public: PublicSite = field(default_factory=PublicSite)
    account: Account = field(default_factory=Account)
    alerts: Alerts = field(default_factory=Alerts)
    billing: Billing = field(default_factory=Billing)
    files: Files = field(default_factory=Files)
    jobs: Jobs = field(default_factory=Jobs)

    # Tables whose rows show that a new city has added something of its own.
    content_tables: tuple[str, ...] = ()
    # Adds examples, given who asked, if there is nothing yet. Returns how many of each.
    add_samples: Callable[[Conn, str], dict[str, int]] | None = None
    assistant_tools: list[AssistantTool] = field(default_factory=list)
    # What other modules may use of this one, found with ``find_offer``. One module at most offers each kind.
    offers: tuple[Offer, ...] = ()


_REGISTERED: dict[str, CivicModule] = {}

# Which modules are in each: ``CivicModule.presets``. "full" is all of them, with everything on.
MODULE_PRESETS: dict[str, dict[str, str]] = {
    "starter": {
        "label": "Starter Town",
        "description": "Essential city website & council basics: Agendas & Minutes, Website & Communications, and basic 311 Complaints.",
    },
    "standard": {
        "label": "Growing Municipality",
        "description": "Adds Online Permits, Public Records/FOIA, City Calendar, and Municipal Citations.",
    },
    "full": {
        "label": "Full Civic Suite",
        "description": "Every municipal module and every advanced capability enabled, including Licensing, Utility Billing, Citations, Code, and Website & Comms.",
    },
}

TABLES = """
CREATE TABLE core_modules (
    module_id  TEXT PRIMARY KEY,
    enabled    BOOLEAN NOT NULL DEFAULT TRUE,
    features   JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def register_module(mod: CivicModule) -> None:
    _REGISTERED[mod.id] = mod
    rate_limit.add_rules(mod.rate_limits)


def _default_enabled_set() -> set[str]:
    """Modules a city starts with: ``ENABLED_MODULES``, or every module in ``modules/`` that starts on."""
    raw = env_settings.enabled_modules
    if raw is None:
        return {m.id for m in _REGISTERED.values() if m.starts_on or is_demo_mode()}
    return {m.strip() for m in raw.split(",") if m.strip()}


def add_missing_modules(conn: Conn) -> None:
    """Every module has a row, on or off, so that a city can switch it."""
    defaults = _default_enabled_set()
    new_city = conn.execute("SELECT 1 FROM core_modules LIMIT 1").fetchone() is None
    for mid, mod in _REGISTERED.items():
        # A city has a city-only module once it has a row for it.
        if mod.city_only and not is_demo_mode():
            continue
        # A new city starts with the optional programs off. A demo site shows everything.
        features = {}
        if new_city and not is_demo_mode():
            features = {f["key"]: False for f in mod.features if f.get("new_install") is False}
        conn.execute(
            "INSERT INTO core_modules (module_id, enabled, features) "
            "VALUES (%s, %s, %s) ON CONFLICT (module_id) DO NOTHING",
            (mid, mid in defaults, Jsonb(features)),
        )


class _Switch(NamedTuple):
    on: bool
    features: dict


def _read_switches() -> dict[str, _Switch]:
    with pool.reading() as conn:
        rows = conn.execute("SELECT module_id, enabled, features FROM core_modules").fetchall()
    return {r["module_id"]: _Switch(r["enabled"], r["features"] if isinstance(r["features"], dict) else {}) for r in rows}


def _switches() -> dict[str, _Switch]:
    """What the city switched on and off, read once for each request."""
    try:
        return once("modules", _read_switches)
    except PoolClosed:
        return {module_id: _Switch(True, {}) for module_id in _default_enabled_set()}
    except PoolTimeout:
        raise
    except Exception as exc:
        logger.warning("Failed to query modules; failing closed", exc_info=True)
        raise Busy("Service temporarily unavailable") from exc


def get_enabled_module_ids() -> list[str]:
    switches = _switches()
    return [mid for mid in _REGISTERED if mid in switches and switches[mid].on]


def get_all_registered_modules() -> list[CivicModule]:
    return list(_REGISTERED.values())


def modules_shown() -> list[CivicModule]:
    """Modules this city may be told about, on or off: all but the city-only ones that are not on here."""
    enabled = set(get_enabled_module_ids())
    return [m for m in _REGISTERED.values() if not m.city_only or m.id in enabled]


def module_of_event(name: str) -> str:
    """The module that an email or webhook event certainly belongs to, or an empty string."""
    return next((m.id for m in _REGISTERED.values() if m.alerts.own_events and name.startswith(m.alerts.own_events)), "")


def staff_permission_for_unchosen(event_key: str) -> str:
    """The permission whose holders are all emailed about this event while nobody is chosen for it, or ""."""
    return next((m.alerts.everyone_unless_chosen[event_key] for m in _REGISTERED.values() if event_key in m.alerts.everyone_unless_chosen), "")


# Staff also choose who hears about late work (sla.py), which is not a module.
SHARED_ALERT_GROUPS = ("sla",)


def permissions_for_alerts(group: str) -> set[str]:
    """The permissions for the work that a group of events is about. Whoever has one can open what an alert links to."""
    if group in SHARED_ALERT_GROUPS:
        return {"settings.manage", *(rule.permission for m in modules_shown() for rule in m.alerts.deadlines)}
    return {f"{group}.manage", *(
        permission for m in modules_shown() for event, permission in m.alerts.everyone_unless_chosen.items()
        if event.startswith(f"{group}_")
    )}


def modules_of_city(conn: Conn) -> list[CivicModule]:
    """The modules this city can switch on and off: all but the city-only ones it was not given."""
    given = {r["module_id"] for r in conn.execute("SELECT module_id FROM core_modules").fetchall()}
    return [m for m in _REGISTERED.values() if not m.city_only or m.id in given]


def give_module(conn: Conn, module_id: str, *, enabled: bool = True) -> bool:
    """Give this city a city-only module. False if it has it already."""
    return conn.execute(
        "INSERT INTO core_modules (module_id, enabled) VALUES (%s, %s) ON CONFLICT (module_id) DO NOTHING",
        (module_id, enabled),
    ).rowcount == 1


def take_module(conn: Conn, module_id: str) -> bool:
    """Take a city-only module away from this city, keeping its records. False if the city did not have it."""
    return conn.execute("DELETE FROM core_modules WHERE module_id = %s", (module_id,)).rowcount == 1


def stored_pdf_kinds() -> list[tuple[str, StoredPdfKind]]:
    """Every kind of stored PDF with the module it belongs to, whether or not the module is on."""
    kinds = [(mod.id, kind) for mod in _REGISTERED.values() for kind in mod.files.pdfs]
    return sorted(kinds, key=lambda found: found[1].position)


def find_stored_pdf_kind(source_type: str) -> tuple[str, StoredPdfKind] | None:
    """The module a kind of stored PDF belongs to and its rules, whether or not the module is on."""
    return next((found for found in stored_pdf_kinds() if found[1].source_type == source_type), None)


def find_payable_kind(item_type: str) -> PayableKind | None:
    """The rules for paying for a kind of item, whether or not its module is on: money may arrive after it is off."""
    return next((kind for mod in _REGISTERED.values() for kind in mod.billing.payables if kind.item_type == item_type), None)


def module_bill_kinds() -> list[BillKind]:
    """The types of bill that modules issue, whether or not each module is on."""
    return [kind for mod in _REGISTERED.values() for kind in mod.billing.bill_kinds]


def find_billed_accounts() -> BilledAccounts | None:
    """Who keeps the accounts that bills belong to, whether or not the module is on. One type of bill at most has them."""
    return next((kind.accounts for kind in module_bill_kinds() if kind.accounts), None)


def permit_types_sold_by_modules(conn: Conn) -> set[int]:
    """Permit types that come with a purchase from another module, so residents cannot apply for them."""
    return {t for mod in _REGISTERED.values() if (sold := mod.billing.sold_permits) for t in sold.types(conn)}


def permits_sold_by_modules(conn: Conn) -> set[int]:
    """The permits that came with such a purchase."""
    return {p for mod in _REGISTERED.values() if (sold := mod.billing.sold_permits) for p in sold.permits(conn)}


def module_migrations(modules: Iterable[CivicModule] | None = None) -> list[migration.Migration]:
    """The migrations of these modules, or of all of them, as they are recorded."""
    listed = _REGISTERED.values() if modules is None else modules
    return [change for m in listed for change in migration.of_module(m.id, m.migrations)]


def folded_migrations(modules: Iterable[CivicModule] | None = None) -> list[Folded]:
    """The folded migrations of these modules, or of all of them, as they are recorded."""
    listed = _REGISTERED.values() if modules is None else modules
    return [folded for m in listed for folded in migration.folded_of_module(m.id, m.folded)]


def feature_routes() -> list[tuple[str, str, str]]:
    """(module, feature, pattern) for the addresses each feature switch turns off."""
    return [(m.id, f["key"], pattern) for m in _REGISTERED.values() for f in m.features for pattern in f.get("routes", ())]


def public_upload_limit(path: str) -> int | None:
    """The size allowed for an upload without an account at this address, or None if there is none."""
    return next(
        (size for m in _REGISTERED.values() for pattern, size in m.public_uploads if re.match(pattern, path)), None
    )


def long_text_limit(route: str) -> int | None:
    """The size allowed for the text that staff save at this method and address, or None for the usual limit."""
    return next((size for m in _REGISTERED.values() for pattern, size in m.long_texts if re.fullmatch(pattern, route)), None)


def find_assistant_tool(name: str) -> tuple[str, AssistantTool] | None:
    """A module's assistant tool, with the module it belongs to."""
    return next(((m.id, tool) for m in _REGISTERED.values() for tool in m.assistant_tools if tool.name == name), None)


def get_enabled_modules() -> list[CivicModule]:
    enabled_ids = set(get_enabled_module_ids())
    return [m for mid, m in _REGISTERED.items() if mid in enabled_ids]


def is_module_enabled(module_id: str) -> bool:
    return module_id in set(get_enabled_module_ids())


def find_offer[T: Offer](kind: type[T], *, even_if_off: bool = False) -> T | None:
    """What a module offers of this kind, or None if that module is off or not in the app.

    ``even_if_off`` is for finishing what began while the module was on, and for reading what it still holds.
    """
    modules = get_all_registered_modules() if even_if_off else get_enabled_modules()
    return next((offer for mod in modules for offer in mod.offers if isinstance(offer, kind)), None)


def find_offers[T: Offer](kind: type[T]) -> list[T]:
    """What every module that is on offers of this kind."""
    return [offer for mod in get_enabled_modules() for offer in mod.offers if isinstance(offer, kind)]


def require_module_enabled(module_id: str):
    def _dep():
        if not is_module_enabled(module_id):
            raise NotFound(f'Module "{module_id}" is disabled')
    return _dep


def _read_hidden_home_cards() -> list:
    with pool.reading() as conn:
        return hidden_home_cards(conn)


def get_hidden_home_cards() -> set[str]:
    """Return the set of service card IDs hidden on the public home page."""
    try:
        cards = once("hidden_home_cards", _read_hidden_home_cards)
        return {str(c).strip().lower() for c in cards if c and str(c).strip()}
    except PoolClosed:
        return set()
    except PoolTimeout:
        raise
    except Exception as exc:
        logger.warning("Failed to query hidden home cards; failing closed", exc_info=True)
        raise Busy("Service temporarily unavailable") from exc


def public_card_modules() -> dict[str, str]:
    """Which module each section of the public home page belongs to."""
    return {
        card: m.id for m in _REGISTERED.values()
        for card in (*(c.id for c in m.public.cards), *((m.id,) if m.public.page else ()))
    }


def is_public_card_enabled(card_id: str) -> bool:
    key = card_id.strip().lower()
    mod_id = public_card_modules().get(key)
    if mod_id and not is_module_enabled(mod_id):
        return False
    return key not in get_hidden_home_cards()


def require_public_card_enabled(card_id: str):
    def _dep():
        if not is_public_card_enabled(card_id):
            raise NotFound(f'Public feature "{card_id}" is disabled')
    return _dep


def is_feature_available(feature: Feature) -> bool:
    """Whether a feature switch may be shown and enabled on this server."""
    return not feature.get("experimental") or env_settings.enable_experimental_features


def get_all_module_features() -> dict[str, dict[str, bool]]:
    switches = _switches()
    out: dict[str, dict[str, bool]] = {}
    for mid, mod in _REGISTERED.items():
        mod_stored = switches[mid].features if mid in switches else {}
        out[mid] = {
            f["key"]: (
                False
                if not is_feature_available(f)
                else bool(mod_stored[f["key"]]) if f["key"] in mod_stored else bool(f.get("default", True))
            )
            for f in mod.features
        }
    return out


def get_module_features(module_id: str) -> dict[str, bool]:
    return get_all_module_features().get(module_id, {})


def is_feature_enabled(module_id: str, feature_key: str) -> bool:
    if not is_module_enabled(module_id):
        return False
    return get_module_features(module_id).get(feature_key, True)


def require_feature_enabled(module_id: str, feature_key: str):
    def _dep():
        if not is_feature_enabled(module_id, feature_key):
            raise NotFound(f'Feature "{feature_key}" in "{module_id}" is disabled')
    return _dep


# Permissions that belong to no module. A module may not declare one of these names (module_checks.py).
SHARED_PERMISSIONS = (
    {"key": "settings.manage", "label": "Manage City Branding, Help Guides, Deadline Alerts & PDF Accessibility"},
    {"key": "billing.manage", "label": "Manage All Bills, Payments, Late Fees & Utility Accounts"},
    {"key": "residents.verify", "label": "Verify Residents' Addresses"},
)


def all_permissions_catalog() -> list[dict]:
    perms: list[dict] = [{"module": "core", "module_name": "Core & Settings", **p} for p in SHARED_PERMISSIONS]
    for mod in get_enabled_modules():
        for p in mod.permissions:
            perms.append({"module": mod.id, "module_name": mod.name, **p})
    return perms


def permission_label(key: str) -> str:
    """A permission as the users screen names it, for a message that says what somebody lacks."""
    named = (*SHARED_PERMISSIONS, *(p for m in get_all_registered_modules() for p in m.permissions))
    return next((str(p["label"]) for p in named if p["key"] == key), key)


def needs_permission(key: str) -> str:
    """The answer to somebody whose account may not do this."""
    return f"Your account does not have the permission “{permission_label(key)}”. An administrator can add it."


def get_module_backup_tables() -> list[BackupTable]:
    tables: list[BackupTable] = []
    for mod in get_all_registered_modules():
        tables.extend(mod.backup_tables)
    return tables
