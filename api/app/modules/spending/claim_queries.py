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

"""The queries about claims."""
from __future__ import annotations

from datetime import date

from psycopg.types.json import Jsonb

from ...db.rows import Conn, Row
from ...saving.writes import insert_row, update_row
from ...text.search_words import each_word
from .claims_history import Claim

# Bills of a month come about 30 days apart, so those are not alike.
_DAYS_APART = 25


def claims(conn: Conn, *, show: str, words: str, limit: int, offset: int, first: date | None = None, last: date | None = None) -> list[Row]:
    """The latest first. Each says how many were found in all, and what they add up to, also past the limit."""
    return conn.execute(
        "SELECT c.id, c.number, c.claimed_on, c.vendor, c.description, c.check_number, c.approved, c.voided, c.amount_cents, c.accounts, "
        "  c.invoice_id IS NULL AND c.amount_cents > 0 AS may_count, "
        "  count(*) OVER () AS found, (sum(c.amount_cents) OVER ())::bigint AS found_cents, "
        "  i.approval_id, COALESCE(a.purpose, '') AS approval_purpose, COALESCE(alike.numbers, '{}') AS alike "
        "FROM spending_claims c LEFT JOIN spending_invoices i ON i.id = c.invoice_id LEFT JOIN spending_approvals a ON a.id = i.approval_id "
        "LEFT JOIN LATERAL ("
        "  SELECT array_agg(o.number ORDER BY o.claimed_on, o.id) AS numbers FROM spending_claims o "
        "  WHERE o.id <> c.id AND lower(o.vendor) = lower(c.vendor) AND o.amount_cents = c.amount_cents AND c.amount_cents > 0 "
        "    AND abs(o.claimed_on - c.claimed_on) <= %(days)s"
        ") alike ON TRUE "
        "WHERE (%(show)s <> 'not_counted' OR (c.invoice_id IS NULL AND c.amount_cents > 0)) "
        "AND (%(show)s <> 'look' OR alike.numbers IS NOT NULL OR NOT c.approved) "
        "AND concat_ws(' ', c.number, c.vendor, c.description, c.check_number, c.accounts::text) ILIKE ALL(%(words)s) "
        "AND (%(first)s::date IS NULL OR c.claimed_on >= %(first)s) AND (%(last)s::date IS NULL OR c.claimed_on <= %(last)s) "
        "ORDER BY c.claimed_on DESC, c.id DESC LIMIT %(limit)s OFFSET %(offset)s",
        {"show": show, "days": _DAYS_APART, "words": each_word(words), "limit": limit, "offset": offset, "first": first, "last": last},
    ).fetchall()


def hold_claims(conn: Conn) -> None:
    """Let one import at a time go on, so that two of the same report do not both add a claim."""
    conn.execute("LOCK TABLE spending_claims IN EXCLUSIVE MODE")


def lock_claim(conn: Conn, claim_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, number, claimed_on, vendor, description, voided, amount_cents, invoice_id FROM spending_claims WHERE id = %s FOR UPDATE", (claim_id,),
    ).fetchone()


def set_invoice(conn: Conn, claim_id: int, invoice_id: int) -> None:
    conn.execute("UPDATE spending_claims SET invoice_id = %s WHERE id = %s", (invoice_id, claim_id))


def save_claim(conn: Conn, claim: Claim, username: str) -> tuple[str, bool]:
    """Whether it was added, changed or unchanged, and whether its amount no longer fits the invoice that counts it."""
    values = {
        "claimed_on": claim.day, "vendor": claim.vendor, "description": claim.description, "check_number": claim.check_number,
        "approved": claim.approved, "voided": claim.voided, "amount_cents": claim.cents, "accounts": claim.accounts,
    }
    saved = conn.execute(
        "SELECT c.id, c.claimed_on, c.vendor, c.description, c.check_number, c.approved, c.voided, c.amount_cents, c.accounts, "
        "  i.amount_cents AS counted_cents FROM spending_claims c LEFT JOIN spending_invoices i ON i.id = c.invoice_id "
        "WHERE lower(c.number) = lower(%s) FOR UPDATE OF c", (claim.number,),
    ).fetchone()
    stored = {**values, "accounts": Jsonb(claim.accounts)}
    if not saved:
        insert_row(conn, "spending_claims", {**stored, "number": claim.number, "created_by": username})
        return "added", False
    differs = saved["counted_cents"] is not None and saved["counted_cents"] != claim.cents
    if all(saved[name] == value for name, value in values.items()):
        return "unchanged", differs
    update_row(conn, "spending_claims", stored, {"id": saved["id"]})
    return "changed", differs
