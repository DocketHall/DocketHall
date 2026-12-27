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

"""Whose permit it is when staff typed it in, and which address reaches the applicant."""

from ...auth.roles import effective_permissions, has_permission
from ...rows import Conn

# Staff who type in an application become its account until the applicant has one. It is their own permit only when it
# carries their own address. True or NULL, so write AND (...) around it; `p` is the permit and `u` its account.
OWN_ADDRESS_SQL = "LOWER(TRIM(p.applicant_email)) = NULLIF(LOWER(TRIM(u.email)), '')"


def entered_for_others(conn: Conn, permit_ids: list[int]) -> set[int]:
    """The permits that staff entered for somebody else, who has no account linked to the permit yet."""
    return {
        r["id"]
        for r in conn.execute(
            f"SELECT p.id, u.role, u.permissions, {OWN_ADDRESS_SQL} AS own FROM permits p JOIN users u ON u.id = p.applicant_user_id "
            "WHERE p.id = ANY(%s)", (permit_ids,),
        ).fetchall()
        if not r["own"] and has_permission({"permissions": effective_permissions(r["role"], r["permissions"])}, "permits.manage")
    }


def resolve_applicant_email(conn: Conn, permit: dict) -> str:
    """Address for notices to the applicant, or "" when there is none that may be used.

    An address typed by an applicant is unproven, so notices go to the verified address of the
    applicant's account. An address entered by staff is used as entered. With none entered, nobody is
    told: the account is then the clerk's, not the applicant's.
    """
    row = conn.execute(
        "SELECT p.applicant_email_set_by, p.applicant_user_id, p.applicant_username, "
        "u.email, COALESCE(u.email_verified, FALSE) AS email_verified "
        "FROM permits p LEFT JOIN users u ON u.id = p.applicant_user_id WHERE p.id = %s",
        (permit["id"],),
    ).fetchone()
    if not row:
        return ""
    others = bool(entered_for_others(conn, [permit["id"]]))
    # Imported records have no applicant account at all.
    no_account = row["applicant_user_id"] is None and not row["applicant_username"]
    typed = (permit.get("applicant_email") or "").strip() if row["applicant_email_set_by"] or others or no_account else ""
    account = (row["email"] or "").strip() if row["email_verified"] and not others else ""
    email = typed or account
    return email if "@" in email else ""


def link_counter_applications(conn: Conn, *, permit_id: int | None = None, user_id: int | None = None) -> None:
    """Give a resident the permits staff entered for them at the counter.

    Only an address the resident has verified counts, and only when staff typed it on a permit that a staff
    account owns, so nobody can reach a permit by claiming an address or by editing one.
    Pass a permit after staff save it, or a user after they verify their address.
    """
    conn.execute(
        "UPDATE permits p SET applicant_user_id = u.id, applicant_username = u.username "
        "FROM users u, users owner "
        "WHERE owner.id = p.applicant_user_id AND owner.role NOT IN ('applicant', 'read_only') "
        "AND p.applicant_email_set_by <> '' AND TRIM(p.applicant_email) <> '' AND p.status <> 'draft' "
        "AND LOWER(TRIM(u.email)) = LOWER(TRIM(p.applicant_email)) "
        "AND u.role = 'applicant' AND u.is_active = TRUE AND u.email_verified = TRUE "
        "AND (SELECT COUNT(*) FROM users o WHERE LOWER(TRIM(o.email)) = LOWER(TRIM(u.email)) "
        "     AND o.is_active = TRUE AND o.email_verified = TRUE) = 1 "
        "AND (%s::bigint IS NULL OR p.id = %s) AND (%s::bigint IS NULL OR u.id = %s)",
        (permit_id, permit_id, user_id, user_id),
    )
