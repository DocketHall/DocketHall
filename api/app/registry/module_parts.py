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

"""What a module can add to the shared parts of the app. ``CivicModule`` in the registry package lists them all."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, NotRequired, TypedDict

from .notification_items import ActionItem, Bell
from .payable import BillKind, FeeLines, PayableKind
from ..db.rows import Conn, Row
from ..text.search_words import ORDINARY
from .tool_call import ToolAction, ToolHandler
from ..text.words import ListedStatusKind

# Its name, its columns, those that hold JSON, and whether it has an ``id`` to continue counting from after a restore.
type BackupTable = tuple[str, list[str], set[str], bool]


class Permission(TypedDict):
    key: str
    label: str


class Feature(TypedDict):
    """A switch inside a module."""

    key: str
    label: str
    description: str
    default: bool
    new_install: NotRequired[bool]  # False: a new city starts with it off.
    experimental: NotRequired[bool]  # True: hidden unless ENABLE_EXPERIMENTAL_FEATURES is set.
    # Patterns of the addresses that it also turns off.
    routes: NotRequired[list[str]]


class NavItem(TypedDict):
    # The staff screen it opens: its address after "/app/".
    section: str
    label: str
    permission: NotRequired[str]
    # Another one that serves as well.
    or_permission: NotRequired[str]
    # The switch it is hidden with.
    feature: NotRequired[str]
    icon: NotRequired[str]
    badge: NotRequired[str]
    # Optional public address (e.g. "/reserve") when the item opens outside "/app/".
    href: NotRequired[str]


class NavGroup(TypedDict):
    id: str
    label: str
    section_title: str
    items: list[NavItem]
    # Without it, the group shows to whoever may see one of its items.
    permission: NotRequired[str]


@dataclass(frozen=True)
class PublicPage:
    """A module's page on the city's website, at ``/services/<module id>``, and its card on the home page.

    The page itself is ``web/src/modules/<module id>/PublicPage.jsx``.
    """

    label: str
    description: str
    action_label: str
    # The filter on the home page that shows the card: city_info, services, meetings or pay_report.
    category: str = "services"


@dataclass(frozen=True)
class TableLink:
    """A column of a module's table that holds the ``id`` of a row in another module's table.

    PostgreSQL enforces it, and empties the column when that row is deleted. It is added once both tables are there,
    so either module works when the other is not in the app.
    """

    table: str
    column: str
    parent: str

    @property
    def name(self) -> str:
        return f"{self.table}_{self.column}_fkey"


@dataclass(frozen=True)
class StoredFiles:
    """A table column that holds the key of a stored file, so that backups and the storage screens find it."""

    table: str
    column: str
    # What the storage screen calls a file: ``{label}`` is replaced by ``label_sql`` for its row.
    label: str
    label_sql: str = "id::text"


@dataclass(frozen=True)
class SavedCopies:
    """Files made from the rows of a table and named in no column. Each is in use while its row exists."""

    # A pattern for their keys, with the row's id as its group.
    key: str
    table: str
    # What the storage screen calls them.
    label: str


@dataclass(frozen=True)
class StoredPdfTable:
    """Where one kind of stored PDF is kept, and how the accessibility tools list, find and replace it.

    Everything here is written into SQL, so it comes only from the module's own code.
    """

    table: str
    # The column that holds the key of the stored file.
    key_column: str
    # What staff see, as SQL for one row of the table.
    title_sql: str
    filename_sql: str
    # Which rows with a file are listed: all of them when empty.
    listed_sql: str = ""
    # Whether the row also has the file's ``size_bytes`` and ``sha256``.
    has_digest: bool = False
    # When the row was added, as SQL. NULL when that is not known.
    added_sql: str = "created_at"
    # The column that says when a later file took the place of the first one, where a file can be replaced.
    stored_column: str = ""

    def files(self, conn: Conn) -> list[Row]:
        """``id``, ``object_key``, ``label`` and ``filename`` of each file, newest first."""
        listed = f" AND {self.listed_sql}" if self.listed_sql else ""
        return conn.execute(
            f"SELECT id, {self.key_column} AS object_key, {self.title_sql} AS label, {self.filename_sql} AS filename "
            f"FROM {self.table} WHERE {self.key_column} <> ''{listed} ORDER BY id DESC"
        ).fetchall()

    def find(self, conn: Conn, source_id: int) -> Row | None:
        """``object_key`` and ``label`` of one file."""
        return conn.execute(
            f"SELECT {self.key_column} AS object_key, {self.title_sql} AS label FROM {self.table} WHERE id = %s",
            (source_id,),
        ).fetchone()

    def stored_at(self, conn: Conn, source_id: int) -> datetime | None:
        """When the file there now was stored, or when the row was added if it has had no other."""
        when = f"COALESCE({self.stored_column}, {self.added_sql})" if self.stored_column else self.added_sql
        row = conn.execute(f"SELECT {when} AS stored_at FROM {self.table} WHERE id = %s", (source_id,)).fetchone()
        return row["stored_at"] if row else None

    def key(self, conn: Conn, source_id: int, lock: str = "") -> str:
        """The key of one file, or "". ``lock`` is empty, ``FOR SHARE`` or ``FOR UPDATE``."""
        row = conn.execute(f"SELECT {self.key_column} FROM {self.table} WHERE id = %s {lock}", (source_id,)).fetchone()
        return (row[0] or "") if row else ""

    def filename(self, conn: Conn, source_id: int) -> str:
        row = conn.execute(f"SELECT {self.filename_sql} AS filename FROM {self.table} WHERE id = %s", (source_id,)).fetchone()
        return (row["filename"] or "") if row else ""

    def replace(self, conn: Conn, source_id: int, new_key: str, size: int, sha256: str) -> None:
        if self.has_digest:
            conn.execute(
                f"UPDATE {self.table} SET {self.key_column} = %s, size_bytes = %s, sha256 = %s WHERE id = %s",
                (new_key, size, sha256, source_id),
            )
        else:
            conn.execute(f"UPDATE {self.table} SET {self.key_column} = %s WHERE id = %s", (new_key, source_id))


def _never_locked(_conn: Conn, _source_id: int) -> bool:
    return False


def _allow_changes(_conn: Conn, _source_id: int) -> None:
    return None


def _may_be_exempt(_conn: Conn, _source_id: int) -> str:
    return ""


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
    # Why this file can never be exempt from the accessibility rule, or "".
    never_exempt: Callable[[Conn, int], str] = _may_be_exempt
    # Whether residents open it on its own, which makes fixing it more urgent.
    resident_facing: bool = True
    # Whether the title inside the file should match the one listed. Not when the app composes that one.
    has_typed_title: bool = True
    # Whether its public address leads to the web version once the PDF is retired.
    can_be_web_only: bool = False
    # Whether its permission also opens the requests from residents and the settings of the PDF tools.
    # Anyone who manages a kind of stored PDF may check a file.
    opens_pdf_tools: bool = False
    # A private file, listed with what the checks find and nothing more: no repair, web version, exemption or sign-off.
    check_only: bool = False


@dataclass(frozen=True)
class RetentionRule:
    """Old records that the city can have deleted after some years (backup/offsite.py)."""

    # The number of years, a setting in ``BackupPolicyIn``. Zero keeps them for good.
    setting: str
    # The name of the count in the answer.
    counted_as: str
    # What they are called in a question: "closed complaints".
    called: str
    # Given the years: how many were deleted, and the keys of their files.
    delete: Callable[[Conn, int], tuple[int, list[str]]]


@dataclass(frozen=True)
class ReadableCopy:
    """Files for people to read in the backup archive, beside the JSON. A restore does not use them."""

    # The tables ``write`` is given, by name.
    tables: tuple[str, ...]
    # File names under ``human/``, and what is in each.
    write: Callable[[dict[str, list[dict]]], dict[str, str | bytes]]


@dataclass(frozen=True)
class LinkPreview:
    """What a chat or social network shows for a link to one public page."""

    title: str
    description: str = ""
    # An address on this site. The city's logo is shown without one.
    image_path: str = ""


@dataclass(frozen=True)
class AccountItem:
    """One line on a resident's My Account page."""

    title: str
    detail: str = ""
    status: str = ""
    # An address on this site.
    href: str = ""
    # The list in app/text/words.py that the status is in.
    status_kind: ListedStatusKind = ""


@dataclass(frozen=True)
class AccountPage:
    """Whose My Account page is being read, and which part of each list."""

    conn: Conn
    user: dict
    # Empty until the person has verified it, so nothing may be matched by email before that.
    email: str
    limit: int
    offset: int


@dataclass(frozen=True)
class AlertTopic:
    """Something people can sign up to be emailed about, and what staff need to write to those who did."""

    id: str
    label: str
    description: str
    permission: str


@dataclass(frozen=True)
class PerformanceReport:
    """A table on the public performance page, and its figure in the summary above. It may name nobody."""

    # The names of the table and of the figure in the answer.
    key: str
    summary_key: str
    # The figure when there is nothing to measure.
    no_summary: Any
    measure: Callable[[Conn], tuple[list[dict], Any]]
    csv_label: str
    # The rest of a line in the download: group, total, completed, on-time rate, average days.
    csv_row: Callable[[dict], list]


@dataclass(frozen=True)
class NewTitle:
    """What a tool creates must not have the title of something already in ``table``, which ``update_tool`` changes."""

    table: str
    kind: str
    update_tool: str
    has_slug: bool = True


@dataclass(frozen=True)
class RecordToChange:
    """The record a tool changes, so that the person confirming is told its title and who can see it."""

    table: str
    id_arg: str
    title_column: str
    visible_column: str
    # The argument that changes who can see it.
    visible_arg: str
    # Without an ID, it is found by its exact title (the ``title_match`` argument), or by its slug if it has one.
    by_title: bool = False
    has_slug: bool = True
    # Or by this column, given in this argument.
    name_column: str = ""
    name_arg: str = ""


@dataclass(frozen=True)
class OpenCase:
    """One piece of work that is not finished, and the day it is due."""

    id: int
    reference: str
    title: str
    detail: str
    status: str
    due: date
    assigned_to: str = ""
    # The list in app/text/words.py that the status is in.
    status_kind: ListedStatusKind = ""


@dataclass(frozen=True)
class DeadlineRule:
    """How long one kind of work may take before staff are warned (sla.py). A city can change the days."""

    # The city's own numbers are saved under this name, so never change it.
    key: str
    # What a city starts with. A later change here does not reach a city that has the rule already.
    label: str
    target_days: int
    warning_days: int
    # Who sees the rule and what is late, besides those who manage the settings.
    permission: str
    # Where staff open one piece of the work, by its id.
    link_to: Callable[[int], str]
    # Unfinished work, oldest first and at most 500. It is given a function that turns the time something started
    # into the last day the rule allows.
    open_cases: Callable[[Conn, Callable[[datetime], date]], list[OpenCase]]
    feature: str = ""  # A switch in the module's ``features``. Nothing is late while it is off.
    days_set_in: str = ""  # Where the days are set, when each piece of work has its own deadline and these do not count.


@dataclass(frozen=True)
class PublicSection:
    """A section of the public site that a city can hide."""

    card: str
    # Who still sees what is in it on the staff screens while it is hidden. Anyone with one of these does.
    staff: tuple[str, ...]
    # The module whose card this is, when it is not the tool's own and may be left out of an installation.
    owner: str = ""


@dataclass(frozen=True)
class AssistantTool:
    """Something the AI assistant can do. A tool that changes data is always confirmed by a person first."""

    name: str
    description: str
    # The assistant offers it to people with any of these. When empty, it is for everyone who is signed in.
    permissions: tuple[str, ...]
    # A handler only reads, on a connection it is given. A tool that changes data has an action (see ``rest_action``).
    handler: ToolHandler | None = None
    parameters: dict = field(default_factory=lambda: {"type": "OBJECT", "properties": {}})
    action: ToolAction | None = None
    changes_data: bool = True
    # Switches in the module's ``features``. It is off when all of these are.
    features: tuple[str, ...] = ()
    # Another module that must be on, and a permission the person needs in it as well.
    also_needs: tuple[str, str] | None = None
    admin_only: bool = False
    # Whether residents can use it on the public site.
    public: bool = False
    # Where the public site shows what it reads. While that is hidden, only the staff it names can use the tool.
    public_section: PublicSection | None = None
    # On a demo site: by default, only a tool that changes nothing.
    open_in_demo: bool | None = None
    # Why it cannot be used now, or None.
    unavailable: Callable[[], str | None] | None = None
    # What the person confirming is told it will do, given the arguments.
    title: Callable[[dict], str] | None = None
    # And who will see the result, when ``publishes`` and ``changes`` do not say.
    audience: Callable[[dict], str] | None = None
    # Arguments that were left out, and what depends on the other arguments.
    defaults: dict[str, Any] = field(default_factory=dict)
    complete: Callable[[dict], dict] | None = None
    # The argument that makes what it creates public. It stays private unless the person asked.
    publishes: str = ""
    new_title: NewTitle | None = None
    changes: RecordToChange | None = None
    # Given the arguments and the actions proposed before it ({"tool", "args"}). Returns the arguments that will run, or raises.
    prepare: Callable[[dict, list[dict]], dict] | None = None

    def __post_init__(self) -> None:
        if self.changes_data and self.handler:
            raise ValueError(f"{self.name} changes data, so it needs an action")

    @property
    def flags(self) -> set[str]:
        """The arguments that are yes or no."""
        return {name for name, about in self.parameters["properties"].items() if about["type"] == "BOOLEAN"}

    @property
    def declaration(self) -> dict:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}

    @property
    def closed_in_demo(self) -> bool:
        return self.changes_data if self.open_in_demo is None else not self.open_in_demo


@dataclass(frozen=True)
class PublicCard:
    """A section of the home page, by its name in the hidden-cards setting. It closes with the module."""

    id: str
    # The address of its page, for the assistant.
    path: str = ""
    # Previews links to ``/<id>/<key>``, given the key. Not asked while the section is hidden.
    preview: Callable[[Conn, str], LinkPreview | None] | None = None


@dataclass(frozen=True)
class FeeLine:
    """One fee on the city's fee schedule, in the words that the module's own screens use."""

    name: str
    fee: str
    note: str = ""
    # The page where it is charged.
    path: str = ""


@dataclass(frozen=True)
class FeeGroup:
    """What the city charges for one kind of thing."""

    title: str
    lines: list[FeeLine]


@dataclass(frozen=True, kw_only=True)
class PublicSite:
    """What a module adds to the city's website."""

    cards: tuple[PublicCard, ...] = ()
    # A page of its own at /services/<module id>, with a card named after the module.
    page: PublicPage | None = None
    # Given what was typed, results in the shape of ``SearchHitOut``. Not asked while the section of the home page
    # with the module's id is hidden.
    search: Callable[[Conn, str], list[dict]] | None = None
    # Where its hits stand among others that match equally well (``search_words``). A hit may carry its own ``tier``.
    search_tier: int = ORDINARY
    # Lines on the transparency page, each with a ``label``, a whole-number ``value`` and the ``tab`` it opens.
    figures: Callable[[Conn], list[dict]] | None = None
    # What the module charges the public, for the fee schedule. Not asked while the section of the home page with the
    # module's id is hidden.
    fees: Callable[[Conn], list[FeeGroup]] | None = None
    # A table on the performance page. Its fields must also be in ``PerformanceOut`` (search_models.py).
    performance: PerformanceReport | None = None
    # What staff still have to correct in what the module tells residents about accessibility.
    accessibility_warnings: Callable[[Conn], list[str]] | None = None
    # The names of city officials, which nobody else may comment under. Asked whether or not the module is on.
    official_names: Callable[[Conn], list[str]] | None = None


@dataclass(frozen=True)
class AccountList:
    """A list on My Account with a design of its own (web/src/core/myAccount)."""

    # Its name in the answer.
    name: str
    read: Callable[[AccountPage], list[dict]]
    # The totals of this list. Those with the same name are added up. Given an empty list while the module is off.
    totals: Callable[[list[dict]], dict[str, int]]


@dataclass(frozen=True, kw_only=True)
class Account:
    """What a module adds to a person's own account."""

    lists: tuple[AccountList, ...] = ()
    # Plain lines, for a module without a design of its own. Always the first ones, whichever page is read.
    items: Callable[[AccountPage], list[AccountItem]] | None = None
    # Given the ID of a user who has just verified their email address, in the same transaction. If it fails, the
    # address stays unverified. Called whether or not the module is on.
    email_verified: Callable[[Conn, int], None] | None = None


@dataclass(frozen=True)
class BellItems:
    """What waits for a person, under the bell, as notifications.py builds it."""

    waiting: Callable[[Bell], list[ActionItem]]


@dataclass(frozen=True, kw_only=True)
class Alerts:
    """Who is told about what happens in a module."""

    # Topics people can sign up to hear about by email.
    topics: tuple[AlertTopic, ...] = ()
    # Groups of events for which staff choose who is told. Events are named ``<group>_<event>``, and the choice needs
    # the permission ``<group>.manage``, or the one in ``chosen_with``.
    groups: tuple[str, ...] = ()
    chosen_with: dict[str, str] = field(default_factory=dict)
    # Events that other systems can be told of, by name, with the label on the webhook screen.
    webhooks: dict[str, str] = field(default_factory=dict)
    # How the names of its emails and webhook events start. Those still waiting are not sent once the module is off.
    own_events: tuple[str, ...] = ()
    # Events about something a member of the public sent in, which someone must see, with the permission for it. While
    # staff have chosen nobody for one, everyone with that permission is emailed.
    everyone_unless_chosen: dict[str, str] = field(default_factory=dict)
    bell: BellItems | None = None
    # Work that should be finished in some number of days, for the deadline alerts and their daily email.
    deadlines: tuple[DeadlineRule, ...] = ()


@dataclass(frozen=True)
class SoldPermits:
    """Permits that residents can only get by buying something from a module."""

    # The permit types.
    types: Callable[[Conn], set[int]]
    # The permits it has sold, which are bought again and not renewed.
    permits: Callable[[Conn], set[int]]


@dataclass(frozen=True, kw_only=True)
class Billing:
    """What a module charges for. Payments asks whether or not the module is on, except where a type says otherwise."""

    payables: tuple[PayableKind, ...] = ()
    # The types of bill it issues. Payments keeps the bills themselves.
    bill_kinds: tuple[BillKind, ...] = ()
    # Fees it charges without a bill, for the reconciliation report.
    fee_lines: FeeLines | None = None
    # A page elsewhere where people pay, or "". Used while the city has not set one for all payments.
    payment_page: Callable[[Conn], str] | None = None
    sold_permits: SoldPermits | None = None


@dataclass(frozen=True)
class EmbeddedFiles:
    """Files whose keys are in text and not in a column."""

    # Each key, with what the storage screen calls the file.
    find: Callable[[Conn], list[tuple[str, str]]]
    # Their folders, which a backup copies whole.
    folders: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class Files:
    """What a module keeps in storage, so that backups, the storage screen and the PDF tools find it."""

    stored: tuple[StoredFiles, ...] = ()
    # What the storage screen calls each of its folders. A folder named after the module needs no entry.
    folders: dict[str, str] = field(default_factory=dict)
    embedded: EmbeddedFiles | None = None
    saved_copies: tuple[SavedCopies, ...] = ()
    pdfs: tuple[StoredPdfKind, ...] = ()


@dataclass(frozen=True, kw_only=True)
class Jobs:
    """Background work, name to function, in each city that has the module on.

    Daily and minute jobs are skipped in a demo. A daily run is recorded as ``<module>.<name>`` (job_runs.py), so
    changing a name can make the job run twice in one day.
    """

    # Run after late fees are added, and before the backup and the deletion of old records.
    daily: dict[str, Callable[[], object]] = field(default_factory=dict)
    minute: dict[str, Callable[[], object]] = field(default_factory=dict)
    # Work that waits in a queue, looked for every ten seconds, also in a demo. Each is given ``should_stop``, to ask
    # before it starts on the next piece. Two processes may run one at the same time, so it must claim each piece.
    queue: dict[str, Callable[[Callable[[], bool]], object]] = field(default_factory=dict)
