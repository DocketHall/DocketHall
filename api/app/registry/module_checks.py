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

"""Mistakes in what the modules supply, found when the server starts rather than when somebody opens a page.

Each module must hold together whichever others are in the app, so a permission of another module is not a mistake here.
An assistant tool may also follow another module's section of the home page, as spot rentals follow Reservations.
``unknown_permissions`` looks for those with all the modules present, in tests/platform/test_module_checks.py.
"""
from collections.abc import Callable, Iterable, Iterator

from . import MODULE_PRESETS, SHARED_PERMISSIONS, CivicModule


def check(modules: Iterable[CivicModule]) -> None:
    """Refuse to start with modules that contradict themselves or each other."""
    if found := problems(list(modules)):
        raise RuntimeError("The modules cannot be used:\n" + "\n".join(f"  {problem}" for problem in found))


def problems(modules: list[CivicModule]) -> list[str]:
    found = [f"{m.id}: {problem}" for m in modules for part in _WITHIN_ONE for problem in part(m)]
    return [*found, *_tool_sections(modules), *_supplied_twice(modules)]


def _cards(m: CivicModule) -> list[str]:
    return [*(card.id for card in m.public.cards), *([m.id] if m.public.page else [])]


def _presets(m: CivicModule) -> Iterator[str]:
    switches = {f["key"] for f in m.features}
    for name, chosen in m.presets.items():
        if name not in MODULE_PRESETS:
            yield f"there is no preset {name!r}"
        if chosen.keys() != switches:
            yield f"the preset {name!r} must set each of its switches, and no others: {_listed(chosen.keys() ^ switches)}"


def _shared_permissions(m: CivicModule) -> Iterator[str]:
    if taken := {p["key"] for p in m.permissions} & {p["key"] for p in SHARED_PERMISSIONS}:
        yield f"these permissions belong to no single module: {_listed(taken)}"


def _switches(m: CivicModule) -> Iterator[str]:
    named = {
        *(item.get("feature", "") for group in m.nav_groups for item in group["items"]),
        *(feature for tool in m.assistant_tools for feature in tool.features),
        *(rule.feature for rule in m.alerts.deadlines),
        *(feature for kind in m.billing.bill_kinds for feature in (kind.late_fee_feature, kind.import_feature)),
    }
    if unknown := named - {f["key"] for f in m.features} - {""}:
        yield f"these switches are not in its features: {_listed(unknown)}"


def _alert_groups(m: CivicModule) -> Iterator[str]:
    if unknown := {m.alerts.chosen_with.get(group, f"{group}.manage") for group in m.alerts.groups} - {p["key"] for p in m.permissions}:
        yield f"its alert groups need these permissions: {_listed(unknown)}"


def _sections(m: CivicModule) -> Iterator[str]:
    named = {
        *(kind.public_card for kind in m.files.pdfs),
        *(kind.public_card for kind in m.billing.bill_kinds),
    }
    if unknown := named - set(_cards(m)) - {""}:
        yield f"these sections of the home page are not in its cards: {_listed(unknown)}"


def _bill_kinds(m: CivicModule) -> Iterator[str]:
    if others := {kind.bill_type for kind in m.billing.bill_kinds if kind.module != m.id}:
        yield f"these types of bill name another module: {_listed(others)}"


def _tables(m: CivicModule) -> Iterator[str]:
    """What is not in a backup would be lost, and so would the files that only it names."""
    columns = {f"{table}.{column}" for table, names, _, _ in m.backup_tables for column in names}
    named = {
        *(f"{files.table}.{files.column}" for files in m.files.stored),
        *(f"{kind.stored_in.table}.{kind.stored_in.key_column}" for kind in m.files.pdfs),
    }
    if unknown := named - columns:
        yield f"these columns with stored files are not in its backup_tables: {_listed(unknown)}"
    tables = {
        *m.content_tables, *(copies.table for copies in m.files.saved_copies),
        *(m.readable_copy.tables if m.readable_copy else ()),
    }
    if unknown := tables - {table for table, _, _, _ in m.backup_tables}:
        yield f"these tables are not in its backup_tables: {_listed(unknown)}"


_WITHIN_ONE = (_presets, _shared_permissions, _switches, _alert_groups, _sections, _bill_kinds, _tables)

# What shared code looks up by name among all the modules, so that only the first or the last would be found.
_NAMES: dict[str, Callable[[CivicModule], Iterable[str]]] = {
    "section of the home page": _cards,
    "permission": lambda m: (p["key"] for p in m.permissions),
    "menu section": lambda m: (item["section"] for group in m.nav_groups for item in group["items"]),
    "assistant tool": lambda m: (tool.name for tool in m.assistant_tools),
    "list on My Account": lambda m: (part.name for part in m.account.lists),
    "alert topic": lambda m: (topic.id for topic in m.alerts.topics),
    "alert group": lambda m: m.alerts.groups,
    "webhook event": lambda m: m.alerts.webhooks,
    "deadline": lambda m: (rule.key for rule in m.alerts.deadlines),
    "performance report": lambda m: [m.public.performance.key] if m.public.performance else [],
    "kind of payment": lambda m: (kind.item_type for kind in m.billing.payables),
    "type of bill": lambda m: (kind.bill_type for kind in m.billing.bill_kinds),
    "kind of stored PDF": lambda m: (kind.source_type for kind in m.files.pdfs),
    "folder in storage": lambda m: m.files.folders,
    "table in the backup": lambda m: (table for table, _, _, _ in m.backup_tables),
    "kind of offer": lambda m: (type(offer).__name__ for offer in m.offers if not offer.from_several),
}


def _tool_sections(modules: list[CivicModule]) -> Iterator[str]:
    cards = {card for m in modules for card in _cards(m)}
    installed = {m.id for m in modules}
    for m in modules:
        named = {
            tool.public_section.card
            for tool in m.assistant_tools
            if tool.public_section and (not tool.public_section.owner or tool.public_section.owner in installed)
        }
        if unknown := named - cards:
            yield f"{m.id}: no module has these sections of the home page: {_listed(unknown)}"


def _supplied_twice(modules: list[CivicModule]) -> Iterator[str]:
    for what, names in _NAMES.items():
        owners: dict[str, list[str]] = {}
        for m in modules:
            for name in names(m):
                owners.setdefault(name, []).append(m.id)
        for name, ids in owners.items():
            if len(ids) > 1:
                yield f"{', '.join(ids)}: more than one {what} is named {name!r}"


def unknown_permissions(modules: Iterable[CivicModule]) -> list[str]:
    """Permissions that something asks for and no module has, so that only administrators could use it."""
    modules = list(modules)
    known = {*(p["key"] for p in SHARED_PERMISSIONS), *(p["key"] for m in modules for p in m.permissions)}
    return [f"{m.id}: {name}" for m in modules for name in sorted(_permissions_named(m) - known)]


def _permissions_named(m: CivicModule) -> set[str]:
    return {
        *(group["permission"] for group in m.nav_groups if "permission" in group),
        *(item["permission"] for group in m.nav_groups for item in group["items"] if "permission" in item),
        *(item["or_permission"] for group in m.nav_groups for item in group["items"] if "or_permission" in item),
        *(name for tool in m.assistant_tools for name in tool.permissions),
        *(tool.also_needs[1] for tool in m.assistant_tools if tool.also_needs),
        *(name for tool in m.assistant_tools if tool.public_section for name in tool.public_section.staff),
        *(topic.permission for topic in m.alerts.topics),
        *(rule.permission for rule in m.alerts.deadlines),
        *(kind.permission for kind in m.billing.bill_kinds),
        *([m.billing.fee_lines.permission] if m.billing.fee_lines else []),
        *(kind.permission for kind in m.files.pdfs),
    }


def _listed(names: Iterable[str]) -> str:
    return ", ".join(sorted(names))
