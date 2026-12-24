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
from dataclasses import asdict, dataclass, field
import logging
import re
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.types.json import Jsonb
from psycopg_pool import PoolClosed
from pydantic import BaseModel, Field

from .env import settings as env_settings
from .audit import record_audit
from .auth.sessions import current_user, require_admin
from .auth.roles import has_permission
from .auth.config import is_demo_mode, require_not_demo_mode
from .db import pool
from .module_queries import save_module
from .locks import AdvisoryLock
from . import migrations, rate_limit
from .registry_models import ModulesOut, PublicModulesOut
from .module_parts import (
    AccountItem,
    AccountPage,
    AlertTopic,
    AssistantTool,
    DeadlineRule,
    LinkPreview,
    PerformanceReport,
    PublicPage,
    ReadableCopy,
    RetentionRule,
    SavedCopies,
    StoredFiles,
    StoredPdfTable,
    TableLink,
)
from .notification_items import Bell
from .offers import Offer
from .payable import BilledAccounts, BillKind, FeeLines, PayableKind
from .rows import Conn
from .site_settings.queries import hidden_home_cards, hide_card_with

logger = logging.getLogger(__name__)


def _never_locked(_conn: Conn, _source_id: int) -> bool:
    return False


def _allow_changes(_conn: Conn, _source_id: int) -> None:
    return None


@dataclass(frozen=True)
class StoredPdfKind:
    """One kind of stored PDF, with its feature's own rules, for the accessibility tools in ``pdf/``.

    Those tools work on every feature's files, so they ask here instead of importing the features.
    """

    source_type: str
    public_card: str
    # What staff need in order to open or change it.
    permission: str
    # The name of its group in the list of checked files, and the place of that group, lowest first.
    label: str
    position: int
    stored_in: StoredPdfTable
    # The address residents open this file at.
    public_url: Callable[[Conn, int], str]
    # Whether residents can open this file now. The module and its public card are checked first.
    is_public: Callable[[Conn, int], bool]
    # Whether the stored file may no longer change, for lists.
    is_locked: Callable[[Conn, int], bool] = _never_locked
    # Refuses a change to a locked file, and keeps it from being locked until the transaction ends.
    require_unlocked: Callable[[Conn, int], None] = _allow_changes
    # Whether residents open it on its own, which makes fixing it more urgent.
    resident_facing: bool = True
    # Whether the title inside the file should match the one listed. Not when the app composes that one.
    has_typed_title: bool = True
    # Whether its public address leads to the web version once the PDF is retired.
    can_be_web_only: bool = False
    # Whether its permission also opens the PDF tools themselves: checking any file, and requests from residents.
    opens_pdf_tools: bool = False


@dataclass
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
    # The starting sets of modules that include it (``MODULE_PRESETS``), with its switches in each.
    presets: dict[str, dict[str, bool]] = field(default_factory=dict)
    # The module this was once part of. At the first start after the split, a city keeps the settings it had there.
    split_from: str = ""
    routers: list[APIRouter] = field(default_factory=list)
    bootstrap: Callable[[], None] = lambda: None
    # The CREATE TABLE statements for its own tables. They may refer to each other and to shared tables such as
    # ``users``. A reference to another module's table goes in ``table_links``.
    tables: str = ""
    table_links: tuple[TableLink, ...] = ()
    permissions: list[dict] = field(default_factory=list)
    nav_groups: list[dict] = field(default_factory=list)
    # Switches inside the module. ``routes`` in one lists patterns of the addresses that it also turns off.
    features: list[dict] = field(default_factory=list)
    # Changes to the module's own tables, numbered from "0001". They run in every city, whether or not it has the
    # module, after those in migrations.py. Never change one that has been released: add another.
    migrations: tuple[migrations.Migration, ...] = ()
    backup_tables: list[tuple[str, list[str], set[str], bool]] = field(default_factory=list)
    stored_pdfs: list[StoredPdfKind] = field(default_factory=list)
    # What staff still have to correct in what the module tells residents about accessibility.
    accessibility_warnings: Callable[[Conn], list[str]] | None = None
    payables: list[PayableKind] = field(default_factory=list)
    # The types of bill it issues. Payments keeps the bills themselves.
    bill_kinds: tuple[BillKind, ...] = ()
    # The accounts that one type of bill belongs to, when it keeps their balances.
    billed_accounts: BilledAccounts | None = None
    # Fees it charges without a bill, for the reconciliation report.
    fee_lines: FeeLines | None = None
    # A page elsewhere where people pay, or "". Used while the city has not set one for all payments.
    payment_page: Callable[[Conn], str] | None = None
    # Given the ID of a user who has just verified their email address, in the same transaction. If it fails, the
    # address stays unverified. Called whether or not the module is on.
    email_verified: Callable[[Conn, int], None] | None = None
    # The names of city officials, which nobody else may comment under. Asked whether or not the module is on.
    official_names: Callable[[Conn], list[str]] | None = None
    # The permit types that residents can only get by buying something from this module.
    sold_permit_types: Callable[[Conn], set[int]] | None = None
    # The permits it has sold, which are bought again and not renewed.
    sold_permits: Callable[[Conn], set[int]] | None = None
    # Sections of the home page, by the name in the hidden-cards setting, that close with the module.
    public_cards: tuple[str, ...] = ()
    public_page: PublicPage | None = None
    # Public search: given a connection and an ILIKE pattern, results in the shape of ``SearchHitOut``. Not asked
    # while the section of the home page with the module's id is hidden.
    search: Callable[[Conn, str], list[dict]] | None = None
    # Previews of links to its public pages, by the first part of the address. Each is given the second part, and is
    # not asked while the section of the home page with that name is hidden.
    link_previews: dict[str, Callable[[Conn, str], LinkPreview | None]] = field(default_factory=dict)
    # The addresses of its public pages, by the section of the home page they belong to.
    public_paths: dict[str, str] = field(default_factory=dict)
    # Lines on the public transparency page, each with a ``label``, a whole-number ``value`` and the ``tab`` it opens.
    public_figures: Callable[[Conn], list[dict]] | None = None
    # A table on the public performance page. Its fields must also be in ``PerformanceOut`` (search_models.py).
    performance: PerformanceReport | None = None
    # Work that should be finished in some number of days, for the deadline alerts and their daily email.
    deadlines: list[DeadlineRule] = field(default_factory=list)
    # Topics people can sign up to hear about by email.
    alert_topics: list[AlertTopic] = field(default_factory=list)
    # My Account: the signed-in person's own things. Match by email only if ``user["email_verified"]``.
    account_items: Callable[[Conn, dict], list[AccountItem]] | None = None
    # The same for a module whose lists have their own design on that page (web/src/core/myAccount), and the totals
    # above them, which are added up when two modules supply the same one.
    account_lists: dict[str, Callable[[AccountPage], list[dict]]] = field(default_factory=dict)
    account_counts: Callable[[dict[str, list[dict]]], dict[str, int]] | None = None
    # The bell: what waits for this person, as notifications.py builds it. Each key starts with the module's id and
    # "-", or with one of ``action_item_keys``.
    action_items: Callable[[Bell], list[dict]] | None = None
    action_item_keys: tuple[str, ...] = ()
    # Groups of events for which staff choose who is told. Events are named ``<group>_<event>``, and the choice needs
    # the permission ``<group>.manage``.
    alert_groups: tuple[str, ...] = ()
    # Events that other systems can be told of, by name, with the label on the webhook screen.
    webhook_events: dict[str, str] = field(default_factory=dict)
    # How the names of its emails and webhook events start. Those still waiting are not sent once the module is off.
    own_events: tuple[str, ...] = ()
    # Run once a day, or every minute, in each city that has the module on. Skipped in a demo. Name to function.
    # Daily jobs run after late fees are added, and before the backup and the deletion of old records.
    daily_jobs: dict[str, Callable[[], object]] = field(default_factory=dict)
    minute_jobs: dict[str, Callable[[], object]] = field(default_factory=dict)
    # The label a daily job's runs are recorded under (job_runs.py), if it is not ``<module>.<name>``. Changing a
    # label can make the job run twice in one day.
    daily_job_labels: dict[str, str] = field(default_factory=dict)
    # Work that waits in a queue, looked for every ten seconds in each city that has the module on, also in a demo.
    # Each is given ``should_stop``, to ask before it starts on the next piece. Two processes may run one at the same
    # time, so it must claim each piece.
    queue_jobs: dict[str, Callable[[Callable[[], bool]], object]] = field(default_factory=dict)
    stored_files: list[StoredFiles] = field(default_factory=list)
    saved_copies: list[SavedCopies] = field(default_factory=list)
    # Files whose keys are in text and not in a column: each key, with what the storage screen calls the file.
    embedded_files: Callable[[Conn], list[tuple[str, str]]] | None = None
    # The folders of those files, which a backup copies whole.
    embedded_folders: tuple[str, ...] = ()
    # What the storage screen calls each of its folders in storage. A folder named after the module needs no entry.
    storage_folders: dict[str, str] = field(default_factory=dict)
    readable_copy: ReadableCopy | None = None
    retention: list[RetentionRule] = field(default_factory=list)
    # Tables whose rows show that a new city has added something of its own, by the name of the count.
    content_tables: dict[str, str] = field(default_factory=dict)
    # Adds examples, given who asked, if there is nothing yet. Returns how many of each.
    add_samples: Callable[[Conn, str], dict[str, int]] | None = None
    # (method, address prefix, requests, seconds) for each visitor. In the address, "*" is any one part, such as an id.
    rate_limits: list[tuple[str, str, int, int]] = field(default_factory=list)
    # (address pattern, bytes) for uploads that need no account, allowing for the form around the file.
    public_uploads: list[tuple[str, int]] = field(default_factory=list)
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

SCHEMA = """
CREATE TABLE IF NOT EXISTS core_modules (
    module_id   TEXT PRIMARY KEY,
    enabled     BOOLEAN NOT NULL DEFAULT TRUE,
    features    JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE core_modules ADD COLUMN IF NOT EXISTS features JSONB NOT NULL DEFAULT '{}'::jsonb;
"""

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
    """Modules a city starts with: ``ENABLED_MODULES``, or every module in ``modules/__init__.py``."""
    raw = env_settings.enabled_modules
    if raw is None:
        return set(_REGISTERED)
    return {m.strip() for m in raw.split(",") if m.strip()}


def bootstrap() -> None:
    defaults = _default_enabled_set()
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.REGISTRY_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)
        new_city = conn.execute("SELECT 1 FROM core_modules LIMIT 1").fetchone() is None
        for mid, mod in _REGISTERED.items():
            # A city has a city-only module once it has a row for it.
            if mod.city_only and not is_demo_mode():
                continue
            if mod.split_from and not new_city:
                _keep_settings_of(conn, mod.split_from, mid)
            # A new city starts with the optional programs off. A demo site shows everything.
            features = {}
            if new_city and not is_demo_mode():
                features = {f["key"]: False for f in mod.features if f.get("new_install") is False}
            conn.execute(
                "INSERT INTO core_modules (module_id, enabled, features) "
                "VALUES (%s, %s, %s) ON CONFLICT (module_id) DO NOTHING",
                (mid, mid in defaults, Jsonb(features)),
            )


def _keep_settings_of(conn: Conn, old: str, new: str) -> None:
    """Part of one module became a module. The first start after the split keeps the city as it was."""
    moved = conn.execute(
        "INSERT INTO core_modules (module_id, enabled, features) "
        "SELECT %s, enabled, features FROM core_modules WHERE module_id = %s "
        "ON CONFLICT (module_id) DO NOTHING RETURNING module_id",
        (new, old),
    ).fetchone()
    if moved:
        # Hiding the old module's card also hid this part of it.
        hide_card_with(conn, new, old)


def get_enabled_module_ids() -> list[str]:
    try:
        with pool.reading() as conn:
            rows = conn.execute(
                "SELECT module_id FROM core_modules WHERE enabled = TRUE"
            ).fetchall()
        enabled = {r[0] for r in rows}
        return [mid for mid in _REGISTERED if mid in enabled]
    except PoolClosed:
        defaults = _default_enabled_set()
        return [mid for mid in _REGISTERED if mid in defaults]
    except Exception as exc:
        logger.warning("Failed to query enabled modules; failing closed", exc_info=True)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc


def get_all_registered_modules() -> list[CivicModule]:
    return list(_REGISTERED.values())


def modules_shown() -> list[CivicModule]:
    """Modules this city may be told about, on or off: all but the city-only ones that are not on here."""
    enabled = set(get_enabled_module_ids())
    return [m for m in _REGISTERED.values() if not m.city_only or m.id in enabled]


def module_of_event(name: str) -> str:
    """The module that an email or webhook event certainly belongs to, or an empty string."""
    return next((m.id for m in _REGISTERED.values() if m.own_events and name.startswith(m.own_events)), "")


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
    kinds = [(mod.id, kind) for mod in _REGISTERED.values() for kind in mod.stored_pdfs]
    return sorted(kinds, key=lambda found: found[1].position)


def find_stored_pdf_kind(source_type: str) -> tuple[str, StoredPdfKind] | None:
    """The module a kind of stored PDF belongs to and its rules, whether or not the module is on."""
    return next((found for found in stored_pdf_kinds() if found[1].source_type == source_type), None)


def find_payable_kind(item_type: str) -> PayableKind | None:
    """The rules for paying for a kind of item, whether or not its module is on: money may arrive after it is off."""
    return next((kind for mod in _REGISTERED.values() for kind in mod.payables if kind.item_type == item_type), None)


def module_bill_kinds() -> list[BillKind]:
    """The types of bill that modules issue, whether or not each module is on."""
    return [kind for mod in _REGISTERED.values() for kind in mod.bill_kinds]


def find_billed_accounts(bill_type: str) -> BilledAccounts | None:
    """Who keeps the accounts that bills of this type belong to, whether or not the module is on."""
    kept = (mod.billed_accounts for mod in _REGISTERED.values())
    return next((accounts for accounts in kept if accounts and accounts.bill_type == bill_type), None)


def permit_types_sold_by_modules(conn: Conn) -> set[int]:
    """Permit types that come with a purchase from another module, so residents cannot apply for them."""
    return {t for mod in _REGISTERED.values() if mod.sold_permit_types for t in mod.sold_permit_types(conn)}


def permits_sold_by_modules(conn: Conn) -> set[int]:
    """The permits that came with such a purchase."""
    return {p for mod in _REGISTERED.values() if mod.sold_permits for p in mod.sold_permits(conn)}


def module_migrations() -> list[migrations.Migration]:
    return [migration for m in _REGISTERED.values() for migration in migrations.of_module(m.id, m.migrations)]


def feature_routes() -> list[tuple[str, str, str]]:
    """(module, feature, pattern) for the addresses each feature switch turns off."""
    return [(m.id, f["key"], pattern) for m in _REGISTERED.values() for f in m.features for pattern in f.get("routes", ())]


def public_upload_limit(path: str) -> int | None:
    """The size allowed for an upload without an account at this address, or None if there is none."""
    return next(
        (size for m in _REGISTERED.values() for pattern, size in m.public_uploads if re.match(pattern, path)), None
    )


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


def require_module_enabled(module_id: str):
    def _dep():
        if not is_module_enabled(module_id):
            raise HTTPException(status_code=404, detail=f'Module "{module_id}" is disabled')
    return _dep


def get_hidden_home_cards() -> set[str]:
    """Return the set of service card IDs hidden on the public home page."""
    try:
        with pool.reading() as conn:
            cards = hidden_home_cards(conn)
        return {str(c).strip().lower() for c in cards if c and str(c).strip()}
    except PoolClosed:
        return set()
    except Exception as exc:
        logger.warning("Failed to query hidden home cards; failing closed", exc_info=True)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc


def public_card_modules() -> dict[str, str]:
    """Which module each section of the public home page belongs to."""
    return {
        card: m.id for m in _REGISTERED.values() for card in (*m.public_cards, *((m.id,) if m.public_page else ()))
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
            raise HTTPException(status_code=404, detail=f'Public feature "{card_id}" is disabled')
    return _dep


def get_all_module_features() -> dict[str, dict[str, bool]]:
    stored: dict[str, dict] = {}
    try:
        with pool.reading() as conn:
            rows = conn.execute("SELECT module_id, features FROM core_modules").fetchall()
        for r in rows:
            mid, feats = r["module_id"], r["features"]
            if isinstance(feats, dict):
                stored[mid] = feats
    except PoolClosed:
        pass
    except Exception as exc:
        logger.warning("Failed to query module features; failing closed", exc_info=True)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc
    out: dict[str, dict[str, bool]] = {}
    for mid, mod in _REGISTERED.items():
        mod_stored = stored.get(mid, {})
        out[mid] = {
            f["key"]: bool(mod_stored[f["key"]]) if f["key"] in mod_stored else bool(f.get("default", True))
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
            raise HTTPException(status_code=404, detail=f'Feature "{feature_key}" in "{module_id}" is disabled')
    return _dep


def all_permissions_catalog() -> list[dict]:
    perms: list[dict] = [
        {"module": "core", "module_name": "Core & Settings", "key": "settings.manage", "label": "Manage City Branding, General Preferences & Backups"},
    ]
    for mod in get_enabled_modules():
        for p in mod.permissions:
            perms.append({"module": mod.id, "module_name": mod.name, **p})
    return perms


def get_module_backup_tables() -> list[tuple[str, list[str], set[str], bool]]:
    tables: list[tuple[str, list[str], set[str], bool]] = []
    for mod in get_all_registered_modules():
        tables.extend(mod.backup_tables)
    return tables


router = APIRouter(prefix="/api", tags=["modules"])


class ModuleToggleIn(BaseModel):
    enabled: bool | None = None
    features: dict[str, bool] | None = Field(default=None, max_length=100)


class PresetApplyIn(BaseModel):
    preset: str = Field(..., max_length=1000)


@router.get("/modules/public", response_model=PublicModulesOut, response_model_exclude_unset=True)
def list_public_modules():
    """Return IDs of currently enabled modules and their enabled sub-features for the public portal."""
    enabled_ids = get_enabled_module_ids()
    all_feats = get_all_module_features()
    return {
        "enabled": enabled_ids,
        "features": {mid: all_feats.get(mid, {}) for mid in enabled_ids},
        "pages": [
            {"id": mid, **asdict(page)} for mid in enabled_ids if (page := _REGISTERED[mid].public_page) is not None
        ],
    }


@router.get("/modules", response_model=ModulesOut, response_model_exclude_unset=True)
def list_modules(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    all_feats = get_all_module_features()
    modules_out = []
    for mod in get_enabled_modules():
        mod_feats = all_feats.get(mod.id, {})
        visible_groups = []
        for grp in mod.nav_groups:
            req_perm = grp.get("permission")
            if req_perm and not has_permission(user, req_perm):
                continue
            visible_items = []
            for it in grp.get("items", []):
                if it.get("permission") and not has_permission(user, it["permission"]):
                    continue
                feat_key = it.get("feature")
                if feat_key and not mod_feats.get(feat_key, True):
                    continue
                visible_items.append(it)
            if visible_items:
                visible_groups.append({
                    "id": grp["id"],
                    "label": grp["label"],
                    "section_title": grp.get("section_title", mod.name),
                    "items": visible_items,
                })
        modules_out.append({
            "id": mod.id,
            "name": mod.name,
            "description": mod.description,
            "enabled_features": mod_feats,
            "nav_groups": visible_groups,
        })

    return {
        "modules": modules_out,
        "permissions_catalog": all_permissions_catalog(),
    }


@router.get("/modules/admin")
def list_modules_admin(_: dict = Depends(require_admin)):
    with pool.connection() as conn:
        modules = modules_of_city(conn)
    enabled_ids = set(get_enabled_module_ids())
    all_feats = get_all_module_features()
    return [
        {
            "id": mod.id,
            "name": mod.name,
            "description": mod.description,
            "enabled": mod.id in enabled_ids,
            "permissions": mod.permissions,
            "features": [
                {
                    "key": f["key"],
                    "label": f["label"],
                    "description": f.get("description", ""),
                    "default": bool(f.get("default", True)),
                    "enabled": all_feats.get(mod.id, {}).get(f["key"], bool(f.get("default", True))),
                }
                for f in mod.features
            ],
        }
        for mod in modules
    ]


@router.get("/modules/admin/presets")
def list_module_presets(_: dict = Depends(require_admin)):
    with pool.connection() as conn:
        modules = modules_of_city(conn)
    return [
        {
            "id": pid,
            "label": p["label"],
            "description": p["description"],
            "enabled_modules": [m.id for m in modules if pid == "full" or pid in m.presets],
        }
        for pid, p in MODULE_PRESETS.items()
    ]


@router.post("/modules/admin/preset")
def apply_module_preset(body: PresetApplyIn, admin: dict = Depends(require_admin)):
    require_not_demo_mode("Applying module presets")
    if body.preset not in MODULE_PRESETS:
        raise HTTPException(status_code=400, detail="Unknown preset")
    with pool.connection() as conn:
        for mod in modules_of_city(conn):
            mid = mod.id
            # The presets are about the modules every city has.
            if mod.city_only and body.preset != "full":
                continue
            is_on = body.preset == "full" or body.preset in mod.presets
            if body.preset == "full":
                feats_map = {f["key"]: True for f in mod.features}
            else:
                ov = mod.presets.get(body.preset, {})
                feats_map = {f["key"]: bool(ov.get(f["key"], f.get("default", True))) for f in mod.features}
            conn.execute(
                "INSERT INTO core_modules (module_id, enabled, features, updated_at) "
                "VALUES (%s, %s, %s, now()) "
                "ON CONFLICT (module_id) DO UPDATE SET enabled = EXCLUDED.enabled, features = EXCLUDED.features, updated_at = now()",
                (mid, is_on, Jsonb(feats_map)),
            )
    record_audit(admin["username"], "module.preset_applied", "modules", body.preset, f"Applied module preset '{body.preset}'")
    return list_modules_admin()


@router.patch("/modules/admin/{module_id}")
def toggle_module_admin(
    module_id: str,
    body: ModuleToggleIn,
    admin: dict = Depends(require_admin),
):
    require_not_demo_mode("Toggling modules")
    with pool.connection() as conn:
        mod = next((m for m in modules_of_city(conn) if m.id == module_id), None)
        if not mod:
            raise HTTPException(status_code=404, detail="Module not found")
        valid_keys = {f["key"] for f in mod.features}
        applied: dict[str, bool] = {}
        if body.features is not None:
            for k, v in body.features.items():
                if k in valid_keys:
                    applied[k] = bool(v)

        new_enabled = save_module(conn, module_id, body.enabled, applied)
    if body.enabled is not None:
        record_audit(
            admin["username"],
            "module.enabled" if new_enabled else "module.disabled",
            "modules",
            module_id,
            f"{'Enabled' if new_enabled else 'Disabled'} module '{module_id}'",
        )
    if applied:
        record_audit(
            admin["username"],
            "module.features_updated",
            "modules",
            module_id,
            f"Updated features for '{module_id}': {applied}",
        )
    return list_modules_admin()
