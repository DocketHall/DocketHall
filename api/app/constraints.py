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

"""The rules the database itself enforces: allowed values, amounts, date order and references.

Added by migration 0010 (migrations.py). A new status or type needs a later migration that widens
its CHECK before any code writes it.
"""
from __future__ import annotations

from dataclasses import dataclass

from psycopg.errors import UndefinedColumn, UndefinedTable

from .rows import Conn, Row, returned_row

# How many offending rows a stopped upgrade names.
_LISTED = 50


def _one_of(column: str, *values: str) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


@dataclass(frozen=True)
class Check:
    """A CHECK constraint. `column` names it and is what a report shows."""

    table: str
    column: str
    rule: str
    suffix: str = "allowed"

    @property
    def name(self) -> str:
        return f"{self.table}_{self.column}_{self.suffix}"


@dataclass(frozen=True)
class Reference:
    """A foreign key.

    Deferrable ones point at a table that a restore fills later (see backup/archive.py).
    """

    table: str
    column: str
    parent: str
    on_delete: str = "SET NULL"
    deferrable: bool = False

    @property
    def name(self) -> str:
        return f"{self.table}_{self.column}_fkey"


def _values(table: str, column: str, *values: str) -> Check:
    return Check(table, column, _one_of(column, *values))


def _not_negative(table: str, column: str) -> Check:
    return Check(table, column, f"{column} >= 0", "not_negative")


_PAYMENT = ("unpaid", "paid", "waived")
_BOOKING = ("held", "confirmed", "expired", "cancelled")

CHECKS: tuple[Check, ...] = (
    # "staff_member" is renamed at each start; an older backup may still hold it until then.
    _values("users", "role", "admin", "admin_staff", "non_admin_staff", "council_member", "applicant", "read_only",
            "staff_member"),
    _values("agenda_items", "todo_status", "", "open", "in_progress", "done"),
    _values("agenda_items", "recurrence", "none", "every_agenda", "monthly", "quarterly", "yearly", "first_agenda_month"),
    _values("agenda_items", "revision_status", "", "revised", "addendum"),
    _values("agendas", "minutes_status", "draft", "approved"),
    _values("agenda_speakers", "status", "waiting", "speaking", "completed", "skipped", "cancelled"),
    _values("agenda_speakers", "stance", "in_favor", "opposed", "neutral"),
    _values("agenda_public_comments", "status", "approved", "hidden"),
    _values("council_submissions", "status", "pending", "accepted", "declined"),
    _values("council_submission_documents", "approval_status", "pending", "approved", "declined"),
    # The last of these are not written today, but payments, renewals and limits treat them as ended or settled.
    _values("permits", "status", "draft", "submitted", "under_review", "needs_info", "approved", "issued", "denied",
            "closed", "revoked", "withdrawn", "expired", "cancelled"),
    _values("permits", "payment_status", *_PAYMENT, "refunded"),
    _values("permits", "permit_kind", "construction", "annual_license"),
    _values("permits", "as_built_status", "not_required", "pending_submission", "under_review", "approved",
            "revision_requested"),
    _values("permit_types", "kind", "construction", "annual_license"),
    _values("permit_types", "expiration_rule", "none", "calendar_year", "one_year"),
    _values("permit_types", "pricing_mode", "fixed_instant", "base_plus_review", "quote_required"),
    _values("permit_types", "as_built_approver_role", "building_inspector", "city_engineer", "zoning_admin", "clerk"),
    _not_negative("permit_uses", "upfront_fee_cents"),
    _not_negative("permit_uses", "escrow_cents"),
    _values("permit_workflow_steps", "status", "pending", "in_progress", "approved", "revisions_required", "na"),
    _values("permit_inspections", "result", "scheduled", "passed", "failed", "partial", "cancelled"),
    _values("permit_links", "link_type", "related", "enables"),
    _values("permit_fee_entries", "entry_type", "fee", "payment", "refund", "waiver", "escrow_deposit",
            "escrow_refund", "adjustment"),
    _values("permit_fee_entries", "category", "base_permit", "state_surcharge", "admin", "planner", "engineer",
            "consultant", "other"),
    _values("permit_fee_entries", "status", *_PAYMENT),
    # An adjustment lowers an assessed fee with a negative amount.
    Check("permit_fee_entries", "amount_cents", "entry_type = 'adjustment' OR amount_cents >= 0", "not_negative"),
    _values("property_surveys", "survey_type", "boundary", "topographic", "as_built", "wetland_shoreland", "other"),
    _values("contractor_licenses", "status", "active", "pending", "suspended", "expired", "revoked"),
    _values("recurring_compliance_programs", "status", "active", "non_compliant", "suspended", "inactive"),
    _values("recurring_compliance_programs", "last_result", "pending", "passed", "failed", "conditional"),
    _values("municipal_bills", "bill_type", "utility", "citation", "license", "misc"),
    _values("municipal_bills", "payment_status", "unpaid", "partial", "paid", "waived", "refunded", "rolled_over",
            "certified_to_tax"),
    _values("municipal_bills", "dispute_status", "", "contested", "upheld", "dismissed", "waived"),
    _not_negative("municipal_bills", "amount_due_cents"),
    _not_negative("municipal_bills", "amount_paid_cents"),
    _values("bill_transactions", "kind", "payment", "refund", "void"),
    _not_negative("bill_transactions", "amount_cents"),
    _values("unapplied_payments", "status", "open", "resolved"),
    _not_negative("unapplied_payments", "amount_cents"),
    Check("billing_automation_settings", "id", "id = 1", "single_row"),
    _not_negative("billing_automation_settings", "flat_fee_cents"),
    Check("utility_billing_settings", "id", "id = 1", "single_row"),
    # "" and "pct" were saved before the setting was validated, and are read as "percent".
    _values("utility_billing_settings", "late_fee_mode", "percent", "flat", "both", "", "pct"),
    _values("utility_accounts", "status", "active", "pending", "closed"),
    _not_negative("utility_tax_certifications", "admin_fee_cents"),
    _values("complaints", "status", "submitted", "investigating", "informal_resolution", "notice_of_violation",
            "hearing_requested", "council_review", "resolved", "dismissed"),
    _values("complaints", "intake_channel", "written", "oral", "anonymous"),
    _values("complaints", "enforcement_stage", "intake", "courtesy_warning", "formal_nov", "reinspection", "citation",
            "abatement", "closed"),
    _values("complaint_reinspections", "outcome", "scheduled", "in_compliance", "non_compliant", "extended"),
    _values("complaint_documents", "doc_category", "evidence", "investigation_report", "notice_of_violation",
            "correspondence", "other"),
    _values("public_works_orders", "status", "open", "assigned", "in_progress", "completed", "cancelled"),
    _values("public_works_orders", "priority", "low", "normal", "high", "emergency", "urgent"),
    _values("municipal_assets", "status", "operational", "needs_maintenance", "out_of_service", "retired"),
    _values("municipal_assets", "condition", "excellent", "good", "fair", "poor", "critical"),
    _values("facility_reservations", "status", "unconfirmed", "pending", "approved", "declined", "cancelled"),
    _values("facility_reservations", "payment_status", *_PAYMENT),
    _values("facility_reservations", "rental_mode", "full_day", "hourly"),
    _values("recreation_programs", "status", "open", "closed", "cancelled"),
    _values("program_registrations", "status", "confirmed", "waitlisted", "cancelled", "declined"),
    _values("program_registrations", "payment_status", *_PAYMENT),
    _values("spot_orders", "status", *_BOOKING, "awaiting_payment"),
    _values("spot_orders", "payment_status", "unpaid", "paid", "partial_refund", "refunded"),
    _not_negative("spot_orders", "total_cents"),
    _values("spot_bookings", "status", *_BOOKING),
    _not_negative("spot_bookings", "price_cents"),
    _not_negative("spot_bookings", "refunded_cents"),
    Check("spot_bookings", "ends_at", "ends_at > starts_at", "after_start"),
    _not_negative("spot_periods", "price_cents"),
    Check("spot_periods", "ends_at", "ends_at > starts_at", "after_start"),
    Check("spot_periods", "sales_open_at", "sales_open_at < ends_at", "before_end"),
    _not_negative("spot_groups", "price_cents"),
    _values("blog_categories", "comment_policy", "disabled", "moderated", "open"),
    _values("blog_categories", "rss_policy", "always_ask", "include", "exclude"),
    _values("blog_posts", "comment_policy_override", "inherit", "disabled", "moderated", "open"),
    _values("blog_comments", "status", "pending", "approved", "rejected"),
    _values("city_notices", "category", "news", "public_notice", "bid", "job"),
    _values("city_forms", "form_kind", "form", "poll"),
    _values("city_form_submissions", "status", "new", "reviewed", "archived"),
    _values("repository_documents", "status", "active", "pending", "expired", "archived", "superseded"),
    _values("public_records_requests", "status", "submitted", "in_review", "ready", "fulfilled", "denied"),
    _values("code_sections", "node_type", "article", "division", "series", "section"),
    _values("core_outbox", "status", "pending", "failed"),
)

# Deleting the record pointed at used to leave the id behind; now the database clears it.
REFERENCES: tuple[Reference, ...] = (
    Reference("agendas", "live_item_id", "agenda_items", deferrable=True),
    Reference("complaints", "complainant_user_id", "users"),
    Reference("complaints", "code_section_id", "code_sections"),
    Reference("public_works_orders", "source_complaint_id", "complaints"),
    Reference("permits", "contractor_id", "contractor_licenses", deferrable=True),
    Reference("permit_documents", "inspection_id", "permit_inspections"),
    Reference("photo_albums", "cover_photo_id", "photo_items", deferrable=True),
    Reference("spot_maps", "permit_type_id", "permit_types"),
    Reference("spot_bookings", "permit_id", "permits"),
    # A certified account cannot be deleted (utilities/accounts.py).
    Reference("utility_tax_certifications", "account_id", "utility_accounts", on_delete="RESTRICT"),
)


def offenders(conn: Conn) -> list[str]:
    """Every stored row that breaks one of the rules, described. It only reads.

    A column that is not there yet is passed over: an upgrade is checked before its earlier migrations add it.
    """
    found: list[str] = []
    for check in CHECKS:
        rows = _read(
            conn,
            f"SELECT id, {check.column} FROM {check.table} WHERE ({check.rule}) IS FALSE ORDER BY id LIMIT {_LISTED}",
        )
        found += [f"{check.table} id {row['id']}: {check.column} = {str(row[check.column])[:80]!r} breaks {check.rule}" for row in rows]
    for ref in REFERENCES:
        rows = _read(
            conn,
            f"SELECT c.id, c.{ref.column} FROM {ref.table} c WHERE c.{ref.column} IS NOT NULL "
            f"AND NOT EXISTS (SELECT 1 FROM {ref.parent} p WHERE p.id = c.{ref.column}) ORDER BY c.id LIMIT {_LISTED}",
        )
        found += [f"{ref.table} id {row['id']}: {ref.column} = {row[ref.column]} names no row of {ref.parent}" for row in rows]
    return found


def _read(conn: Conn, query: str) -> list[Row]:
    try:
        with conn.transaction():
            return conn.execute(query).fetchall()
    except (UndefinedColumn, UndefinedTable):
        return []


def table_there(conn: Conn, table: str) -> bool:
    return returned_row(conn.execute("SELECT to_regclass(%s)", (table,)))[0] is not None


def add_constraints(conn: Conn) -> None:
    """Add every rule, or none: rows that break one are listed and left as they are.

    A rule about a table that is not there is left out: a server without a module's folder does not make its tables.
    """
    found = offenders(conn)
    if found:
        listed = "\n  ".join(found[:_LISTED])
        raise RuntimeError(
            f"Upgrade stopped: stored rows break the database's rules, and nothing was changed."
            f"\n  {listed}\nCorrect each row (clear a reference that names no row), then start again."
        )
    there = {
        table for table in {c.table for c in CHECKS} | {name for r in REFERENCES for name in (r.table, r.parent)}
        if table_there(conn, table)
    }
    for check in CHECKS:
        if check.table not in there:
            continue
        conn.execute(f"ALTER TABLE {check.table} ADD CONSTRAINT {check.name} CHECK ({check.rule})")
    for ref in REFERENCES:
        if ref.table not in there or ref.parent not in there:
            continue
        later = " DEFERRABLE INITIALLY IMMEDIATE" if ref.deferrable else ""
        conn.execute(
            f"ALTER TABLE {ref.table} ADD CONSTRAINT {ref.name} FOREIGN KEY ({ref.column}) "
            f"REFERENCES {ref.parent}(id) ON DELETE {ref.on_delete}{later}"
        )


def clear_missing_references(table_rows: dict[str, list[dict]], has_users: bool) -> None:
    """Older backups can name records that were already deleted; those references are restored empty."""
    for ref in REFERENCES:
        # Without the users table, account ids are matched to this site's accounts instead.
        if ref.on_delete != "SET NULL" or (ref.parent == "users" and not has_users):
            continue
        rows = table_rows.get(ref.table, [])
        present = {row.get("id") for row in table_rows.get(ref.parent, [])}
        for row in rows:
            if row.get(ref.column) is not None and row[ref.column] not in present:
                row[ref.column] = None
