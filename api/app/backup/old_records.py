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

"""Deleting the records that are older than the city keeps them, and the question that comes first."""
from ..saving.ask_first import ask_first
from ..audit import delete_old_entries
from ..registry import get_all_registered_modules
from ..db.rows import Conn

_AUDIT_LOG = "retention_audit_years"


def delete_old_records(conn: Conn, cfg: dict) -> tuple[dict[str, int], list[str]]:
    """Delete what is older than its period. Answers how many of each kind, and the files to delete afterwards."""
    pruned: dict[str, int] = {"audit_pruned": 0}
    keys_to_remove: list[str] = []
    for rule in (r for m in get_all_registered_modules() for r in m.retention):
        pruned[rule.counted_as] = 0
        years = int(cfg.get(rule.setting) or 0)
        if years > 0:
            pruned[rule.counted_as], keys = rule.delete(conn, years)
            keys_to_remove.extend(keys)
    a_yrs = int(cfg.get(_AUDIT_LOG) or 0)
    if a_yrs > 0:
        pruned["audit_pruned"] = delete_old_entries(conn, a_yrs)
    return pruned, keys_to_remove


def ask_to_delete_old_records(conn: Conn, cfg: dict, title: str, *, because: str, button: str) -> None:
    """Ask with the number of records that are old enough now, found by deleting them and taking that back."""
    with conn.transaction(force_rollback=True):
        found, _ = delete_old_records(conn, cfg)
    called = {r.counted_as: r.called for m in get_all_registered_modules() for r in m.retention} | {"audit_pruned": "audit log entries"}
    now = ", ".join(f"{number:,} {called[kind]}" for kind, number in sorted(found.items()) if number)
    ask_first(
        "delete_old_records", title, button=button, danger=True,
        because=[because, f"Old enough now: {now or 'nothing'}.", "They are deleted for good, with their files. This cannot be undone."],
    )


def deletes_more(new: dict, old: dict) -> bool:
    """Whether these settings delete a record that the old ones would still keep."""
    if not new.get("retention_enabled"):
        return False
    settings = [_AUDIT_LOG, *(r.setting for m in get_all_registered_modules() for r in m.retention)]
    periods = [(int(new.get(key) or 0), int(old.get(key) or 0) if old.get("retention_enabled") else 0) for key in settings]
    return any(years and (not before or years < before) for years, before in periods)
