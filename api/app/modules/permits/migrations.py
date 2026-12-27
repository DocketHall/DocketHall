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

"""Changes to the permit tables since they were first released."""
from __future__ import annotations

from psycopg import sql

from ...stand_ins import SYSTEM
from ...audit import record_audit
from ...migrations import Migration
from ...rows import Conn, returned_row
from ...unique_names import Name, OneOfEach
from .fees import compute_permit_ledger_cents, quoted_fee_for_submission, with_quoted_fee


def _paid_only_when_the_ledger_says_so(conn: Conn) -> None:
    """Staff could once mark a permit paid without a payment. Its ledger has always shown the fee as owed."""
    for permit in conn.execute("SELECT id, fee_amount FROM permits WHERE payment_status = 'paid'").fetchall():
        entries = conn.execute(
            "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s", (permit["id"],)
        ).fetchall()
        ledger = with_quoted_fee([dict(e) for e in entries], permit["fee_amount"], "paid")
        if compute_permit_ledger_cents(ledger)["balance_due_cents"] > 0:
            conn.execute("UPDATE permits SET payment_status = 'unpaid' WHERE id = %s", (permit["id"],))


def _one_amount_for_each_item(conn: Conn) -> None:
    """The fee of a permit item was any text. What is not one amount, such as "$150 + $100/hr", becomes its note."""
    conn.execute("ALTER TABLE permit_uses ADD COLUMN IF NOT EXISTS fee_note TEXT NOT NULL DEFAULT ''")
    for item in conn.execute("SELECT id, fee_amount FROM permit_uses WHERE fee_amount <> ''").fetchall():
        if quoted_fee_for_submission(item["fee_amount"]):
            continue
        # "-50" and "1,23" say nothing that a note could keep.
        words = item["fee_amount"].strip() if any(c.isalpha() for c in item["fee_amount"]) else ""
        conn.execute("UPDATE permit_uses SET fee_amount = '', fee_note = %s WHERE id = %s", (words, item["id"]))


_PARCEL_TEXTS = ("address", "building_name", "suite_name", "owner_name", "lot", "block", "section", "notes", "zoning_district")


def _merge_parcels(conn: Conn) -> None:
    """Join parcels whose IDs differ only in capitals: the oldest stays, and takes what it lacks from the others."""
    for ids in conn.execute(
        "SELECT array_agg(id ORDER BY id) AS ids FROM permit_parcels GROUP BY LOWER(parcel_id)"
    ).fetchall():
        kept, *others = ids["ids"]
        for other in others:
            conn.execute(
                sql.SQL(
                    "UPDATE permit_parcels k SET {}, latitude = COALESCE(k.latitude, o.latitude), longitude = COALESCE(k.longitude, o.longitude) "
                    "FROM permit_parcels o WHERE k.id = %s AND o.id = %s"
                ).format(sql.SQL(", ").join(
                    sql.SQL("{0} = CASE WHEN k.{0} = '' THEN o.{0} ELSE k.{0} END").format(sql.Identifier(text)) for text in _PARCEL_TEXTS
                )),
                (kept, other),
            )
            conn.execute("UPDATE property_surveys SET property_id = %s WHERE property_id = %s", (kept, other))
            gone = returned_row(conn.execute("DELETE FROM permit_parcels WHERE id = %s RETURNING *", (other,)))
            left = "; ".join(f"{text.replace('_', ' ')}: {gone[text]}" for text in _PARCEL_TEXTS if gone[text])
            record_audit(
                SYSTEM, "permits.parcel_merged", "permit_parcels", kept, f"Joined parcel {gone['parcel_id']} into this one. It had {left or 'no details'}",
                conn=conn,
            )


def _drop_first_license_index(conn: Conn) -> None:
    conn.execute("DROP INDEX IF EXISTS contractor_licenses_number_any_case_uniq")


MIGRATIONS = (
    Migration(
        "0001",
        "certificates_and_public_codes",
        # certificate_override_*: a certificate of occupancy that staff issued although an inspection had not passed.
        # verify_code: in the QR code of a printed permit or compliance certificate, for anyone to check it by. It
        # cannot be guessed; every existing row gets its own.
        """
        ALTER TABLE permits ADD COLUMN certificate_override_reason TEXT NOT NULL DEFAULT '';
        ALTER TABLE permits ADD COLUMN certificate_override_by TEXT NOT NULL DEFAULT '';
        ALTER TABLE permits ADD COLUMN certificate_override_at TIMESTAMPTZ;
        ALTER TABLE permits ADD COLUMN verify_code TEXT NOT NULL DEFAULT replace(gen_random_uuid()::text, '-', '');
        ALTER TABLE recurring_compliance_programs
            ADD COLUMN verify_code TEXT NOT NULL DEFAULT replace(gen_random_uuid()::text, '-', '');
        CREATE UNIQUE INDEX permits_verify_code_uniq ON permits (verify_code);
        CREATE UNIQUE INDEX recurring_compliance_programs_verify_code_uniq ON recurring_compliance_programs (verify_code);
        """,
    ),
    Migration(
        "0002",
        "document_checklist",
        # extra_documents: what a catalog item asks for besides plans, insurance and a survey.
        # checklist_item: which of those an uploaded file answers.
        """
        ALTER TABLE permit_uses ADD COLUMN extra_documents JSONB NOT NULL DEFAULT '[]'::jsonb;
        ALTER TABLE permit_documents ADD COLUMN checklist_item TEXT NOT NULL DEFAULT '';
        """,
    ),
    Migration(
        "0003",
        "compliance_certificate_override",
        # A certificate of compliance that an administrator issued although the property had not passed.
        """
        ALTER TABLE recurring_compliance_programs ADD COLUMN certificate_override_reason TEXT NOT NULL DEFAULT '';
        ALTER TABLE recurring_compliance_programs ADD COLUMN certificate_override_by TEXT NOT NULL DEFAULT '';
        ALTER TABLE recurring_compliance_programs ADD COLUMN certificate_override_at TIMESTAMPTZ;
        """,
    ),
    Migration(
        "0004",
        "fee_line_payments",
        # paid_fee_id: on a payment, the fee line it was recorded against. No reference is enforced: the money
        # stays on the ledger when a new calculation removes the line.
        """
        ALTER TABLE permit_fee_entries ADD COLUMN paid_fee_id BIGINT;
        """,
    ),
    Migration(
        "0005",
        "license_number_any_case",
        # This made an index that stopped at two numbers that differ only in capitals. 0012 makes it and numbers them.
        "",
    ),
    Migration(
        "0006",
        "license_checked",
        # False while a contractor's license number is only what the holder of an account typed, and staff have not
        # reviewed it. Anybody can type any number, so permits that name the number do not use that registration.
        """
        ALTER TABLE contractor_licenses ADD COLUMN license_checked BOOLEAN NOT NULL DEFAULT TRUE;
        """,
    ),
    Migration(
        "0007",
        "priced_by_project_value",
        # "valuation": the fee is worked out from the project's value and the city's bracket table on applying.
        """
        ALTER TABLE permit_types DROP CONSTRAINT permit_types_pricing_mode_allowed;
        ALTER TABLE permit_types ADD CONSTRAINT permit_types_pricing_mode_allowed
            CHECK (pricing_mode IN ('fixed_instant', 'base_plus_review', 'quote_required', 'valuation'));
        """,
    ),
    Migration(
        "0008",
        "revocation_reason",
        # revocation_reason: why a revoked permit was revoked. Its holder reads it; nobody else outside City Hall does.
        # revoked_from_status: the status a staff revocation took it from, which reinstating gives back. Blank for a
        # permit that followed a cancelled purchase or was imported as revoked: staff do not reinstate those.
        """
        ALTER TABLE permits ADD COLUMN revocation_reason TEXT NOT NULL DEFAULT '';
        ALTER TABLE permits ADD COLUMN revoked_from_status TEXT NOT NULL DEFAULT '';
        """,
    ),
    Migration(
        "0009",
        "inspection_requests_and_occupancy",
        # awaiting_confirmation: an applicant asked for the visit and staff have not confirmed it.
        # gives_occupancy: the certificate for this item is one of occupancy; the others are of completion.
        """
        ALTER TABLE permit_inspections ADD COLUMN awaiting_confirmation BOOLEAN NOT NULL DEFAULT FALSE;
        UPDATE permit_inspections SET awaiting_confirmation = TRUE WHERE result = 'scheduled' AND inspector = '';
        ALTER TABLE permit_uses ADD COLUMN gives_occupancy BOOLEAN NOT NULL DEFAULT FALSE;
        UPDATE permit_uses SET gives_occupancy = TRUE
            WHERE name ~* '(new (home|house|dwelling|building)|certificate of occupancy)';
        """,
    ),
    Migration("0010", "paid_only_when_the_ledger_says_so", _paid_only_when_the_ledger_says_so, repeat_on_restore=True),
    # Parcels are looked up whatever the capitals of their ID.
    OneOfEach("0011", "one_parcel_and_permit_type_of_each", names=(
        Name("permit_parcels", "parcel_id"), Name("permit_types", "name"), Name("permit_uses", "name", within="permit_type_id"),
    ), first=_merge_parcels),
    # Licenses are looked up whatever the capitals. A city may have the index that 0005 used to make.
    OneOfEach("0012", "one_license_of_each_number", names=(Name("contractor_licenses", "license_number"),), first=_drop_first_license_index),
    Migration("0013", "one_amount_for_each_permit_item", _one_amount_for_each_item, repeat_on_restore=True),
)
