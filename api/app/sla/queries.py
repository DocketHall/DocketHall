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

"""The SQL behind the deadline rules."""
from __future__ import annotations

from ..db.rows import Conn, Row, returned_row
from ..registry.module_parts import DeadlineRule

_COLUMNS = (
    "rule_key, label, module_id, target_days, warning_days, "
    "escalation_email, auto_escalate, enabled, updated_by, updated_at"
)


def add_rule_if_missing(conn: Conn, module_id: str, rule: DeadlineRule) -> None:
    conn.execute(
        "INSERT INTO core_sla_rules (rule_key, label, module_id, target_days, warning_days) "
        "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (rule_key) DO NOTHING",
        (rule.key, rule.label, module_id, rule.target_days, rule.warning_days),
    )


def target_of_rule(conn: Conn, rule_key: str) -> Row | None:
    """Its target days, and whether it is on."""
    return conn.execute(
        "SELECT target_days, enabled FROM core_sla_rules WHERE rule_key = %s",
        (rule_key,),
    ).fetchone()


def all_rules(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {_COLUMNS} FROM core_sla_rules ORDER BY rule_key").fetchall()


def lock_rule_days(conn: Conn, rule_key: str) -> Row:
    return returned_row(conn.execute("SELECT target_days, warning_days FROM core_sla_rules WHERE rule_key = %s FOR UPDATE", (rule_key,)))


def update_rule(
    conn: Conn, rule_key: str, *, target_days: int | None, warning_days: int | None, escalation_email: str | None,
    auto_escalate: bool | None, enabled: bool | None, username: str,
) -> Row | None:
    """Change what is not None."""
    return conn.execute(
        "UPDATE core_sla_rules SET "
        "target_days = COALESCE(%s, target_days), "
        "warning_days = COALESCE(%s, warning_days), "
        "escalation_email = COALESCE(%s, escalation_email), "
        "auto_escalate = COALESCE(%s, auto_escalate), "
        "enabled = COALESCE(%s, enabled), "
        "updated_by = %s, updated_at = now() "
        f"WHERE rule_key = %s RETURNING {_COLUMNS}",
        (target_days, warning_days, escalation_email, auto_escalate, enabled, username, rule_key),
    ).fetchone()
