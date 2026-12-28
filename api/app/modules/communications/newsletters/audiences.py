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

"""Resolve mailing list members and DocketHall groups (roles, boards, departments)."""
from __future__ import annotations

from .... import subscriptions
from ....registry import get_enabled_module_ids
from ....rows import Conn, returned_row

ROLE_LABELS: dict[str, str] = {
    "admin": "Admins",
    "council_member": "Council Members",
    "admin_staff": "Administrative Staff",
    "non_admin_staff": "Non-Administrative Staff",
    "applicant": "Applicants / Citizens",
    "read_only": "Read-Only Users",
}


def list_audiences(conn: Conn) -> dict[str, list[dict]]:
    """Return available mailing list audiences and DocketHall groups with recipient counts."""
    enabled = set(get_enabled_module_ids())
    topics = subscriptions._topics()
    sub_counts_rows = conn.execute(
        "SELECT topic, COUNT(*) AS n FROM public_subscriptions WHERE is_active = TRUE GROUP BY topic"
    ).fetchall()
    sub_counts = {r["topic"]: int(r["n"]) for r in sub_counts_rows}
    all_subs = int(
        returned_row(conn.execute("SELECT COUNT(DISTINCT LOWER(BTRIM(email))) FROM public_subscriptions WHERE is_active = TRUE"))[0]
    )

    lists: list[dict] = [{"id": "all", "label": "All Active Subscribers", "kind": "list", "count": all_subs}]
    for topic_id, (module_id, topic) in topics.items():
        if module_id in enabled:
            lists.append({
                "id": topic_id,
                "label": topic.label,
                "kind": "list",
                "count": sub_counts.get(topic_id, 0),
            })

    all_users = len(subscriptions.active_user_emails(conn))
    groups: list[dict] = [{"id": "users", "label": "All Active DocketHall Users", "kind": "group", "count": all_users}]

    role_rows = conn.execute(
        "SELECT role, COUNT(DISTINCT LOWER(BTRIM(email))) AS n FROM users "
        "WHERE is_active = TRUE AND BTRIM(email) <> '' GROUP BY role ORDER BY role"
    ).fetchall()
    for r in role_rows:
        role_key = r["role"]
        groups.append({
            "id": f"role:{role_key}",
            "label": f"Role: {ROLE_LABELS.get(role_key, role_key)}",
            "kind": "group",
            "count": int(r["n"]),
        })

    board_rows = conn.execute(
        "SELECT board_name, COUNT(DISTINCT LOWER(BTRIM(email))) AS n FROM city_board_members "
        "WHERE is_vacant = FALSE AND BTRIM(email) <> '' GROUP BY board_name ORDER BY board_name"
    ).fetchall()
    for r in board_rows:
        name = r["board_name"]
        groups.append({
            "id": f"board:{name}",
            "label": f"Board: {name}",
            "kind": "group",
            "count": int(r["n"]),
        })

    dept_rows = conn.execute(
        "SELECT department, COUNT(DISTINCT LOWER(BTRIM(email))) AS n FROM city_directory_entries "
        "WHERE BTRIM(department) <> '' AND BTRIM(email) <> '' GROUP BY department ORDER BY department"
    ).fetchall()
    for r in dept_rows:
        dept = r["department"]
        groups.append({
            "id": f"dept:{dept}",
            "label": f"Department: {dept}",
            "kind": "group",
            "count": int(r["n"]),
        })

    return {"lists": lists, "groups": groups}


def audience_label(audience_id: str) -> str:
    if audience_id == "all":
        return "All Active Subscribers"
    if audience_id == "users":
        return "All Active DocketHall Users"
    if audience_id.startswith("role:"):
        role = audience_id.split(":", 1)[1]
        return f"Role: {ROLE_LABELS.get(role, role)}"
    if audience_id.startswith("board:"):
        return f"Board: {audience_id.split(':', 1)[1]}"
    if audience_id.startswith("dept:"):
        return f"Department: {audience_id.split(':', 1)[1]}"
    return subscriptions.topic_label(audience_id)


def _audience_emails(conn: Conn, audience_id: str) -> list[tuple[str, str]]:
    """Return ``(email, unsubscribe_token)`` pairs for a single list or group id."""
    if audience_id == "all":
        rows = conn.execute(
            "SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email, token FROM public_subscriptions "
            "WHERE is_active = TRUE ORDER BY LOWER(BTRIM(email)), id DESC"
        ).fetchall()
        return [(r["email"], r["token"]) for r in rows]
    if audience_id == "users":
        return [(em, "") for em in subscriptions.active_user_emails(conn)]
    if audience_id.startswith("role:"):
        role = audience_id.split(":", 1)[1]
        rows = conn.execute(
            "SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email FROM users "
            "WHERE is_active = TRUE AND role = %s AND BTRIM(email) <> '' ORDER BY LOWER(BTRIM(email)), id DESC",
            (role,),
        ).fetchall()
        return [(r["email"], "") for r in rows]
    if audience_id.startswith("board:"):
        board = audience_id.split(":", 1)[1]
        rows = conn.execute(
            "SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email FROM city_board_members "
            "WHERE is_vacant = FALSE AND board_name = %s AND BTRIM(email) <> '' ORDER BY LOWER(BTRIM(email)), id DESC",
            (board,),
        ).fetchall()
        return [(r["email"], "") for r in rows]
    if audience_id.startswith("dept:"):
        dept = audience_id.split(":", 1)[1]
        rows = conn.execute(
            "SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email FROM city_directory_entries "
            "WHERE department = %s AND BTRIM(email) <> '' ORDER BY LOWER(BTRIM(email)), id DESC",
            (dept,),
        ).fetchall()
        return [(r["email"], "") for r in rows]
    rows = conn.execute(
        "SELECT BTRIM(email) AS email, token FROM public_subscriptions "
        "WHERE topic = %s AND is_active = TRUE ORDER BY id",
        (audience_id,),
    ).fetchall()
    return [(r["email"], r["token"]) for r in rows]


def resolve_recipients(conn: Conn, audience_ids: list[str]) -> list[tuple[str, str]]:
    """Merge and deduplicate recipients across multiple lists and groups.

    If an email appears in both a mailing list (with an unsubscribe token) and a
    DocketHall group (without a token), the unsubscribe token is preserved.
    """
    chosen: dict[str, tuple[str, str]] = {}
    for aid in audience_ids:
        clean = aid.strip()
        if not clean:
            continue
        for email, token in _audience_emails(conn, clean):
            key = email.lower()
            if key not in chosen or (not chosen[key][1] and token):
                chosen[key] = (email, token)
    return list(chosen.values())
