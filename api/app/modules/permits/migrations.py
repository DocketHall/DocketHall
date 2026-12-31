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
import re
from collections.abc import Mapping

from ...migrations import Migration
from ...registry.module_queries import fold_module
from ...values.money import read_cents
from ...db.rows import Conn
from ...schema_changes.text_to_cents import OldAmount, TextToCents, one_amount
from ...schema_changes.text_to_dates import TextToDates
from .fees.totals import read_listed_fee
from .parcels.property_links import link_permits_to_parcels

_FIRST_NUMBER_RE = re.compile(r"\d+(?:\.\d{1,2})?|\.\d{1,2}")


def _listed_fee(text: str) -> Mapping[str, object]:
    fee = read_listed_fee(text)
    return {"fee_amount_cents": fee.cents, "fee_is_yearly": fee.yearly}


def _quoted_fee(text: str) -> Mapping[str, object]:
    """What an applicant was quoted. Words that name no amount never charged anything: staff worked the fee out."""
    return {"fee_amount_cents": read_listed_fee(text).cents}


def _estimated_value(text: str) -> Mapping[str, object]:
    """The first number in it, as the reports have always counted a value such as "about $15,000"."""
    number = _FIRST_NUMBER_RE.search(text.replace(",", ""))
    return {"estimated_value_cents": read_cents(number[0] if number else text)}


def _add_references(conn: Conn) -> None:
    conn.execute(
        "UPDATE permit_fee_entries p SET paid_fee_id = NULL WHERE paid_fee_id IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM permit_fee_entries f WHERE f.id = p.paid_fee_id)"
    )
    if not conn.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
        "AND table_name = 'permits' AND column_name = 'property_id'"
    ).fetchone():
        # Deferrable, because a restore fills the tables in an order of its own.
        conn.execute("""
            ALTER TABLE permits ADD COLUMN property_id BIGINT;
            ALTER TABLE permits ADD CONSTRAINT permits_property_id_fkey FOREIGN KEY (property_id)
                REFERENCES permit_parcels(id) ON DELETE SET NULL DEFERRABLE;
            CREATE INDEX permits_property_idx ON permits (property_id);
            ALTER TABLE permit_fee_entries ADD CONSTRAINT permit_fee_entries_paid_fee_id_fkey FOREIGN KEY (paid_fee_id)
                REFERENCES permit_fee_entries(id) ON DELETE SET NULL DEFERRABLE;
            CREATE INDEX permit_fee_entries_paid_fee_idx ON permit_fee_entries (paid_fee_id);
        """)
    link_permits_to_parcels(conn)


MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version="0001",
        name="days_to_decide",
        # Every permit used to have 60 days, or 120 once extended, from its complete date. Those whose clock runs keep
        # that as their own numbers. Which types have a deadline is for the city to say.
        up="""
        ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS decision_days INTEGER
            CONSTRAINT permit_types_decision_days_allowed CHECK (decision_days BETWEEN 1 AND 730);
        ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS decision_days_extended INTEGER
            CONSTRAINT permit_types_decision_days_extended_allowed CHECK (
                decision_days_extended IS NULL
                OR (decision_days IS NOT NULL AND decision_days_extended > decision_days AND decision_days_extended <= 730)
            );
        UPDATE permits
        SET planning_data = planning_data || '{"decision_days": 60, "decision_days_extended": 120}'::jsonb
        WHERE COALESCE(planning_data->>'complete_date', '') <> '' AND planning_data->'decision_days' IS NULL;
        """,
        repeat_on_restore=True,
    ),
    TextToDates(
        version="0002",
        name="inspection_days",
        columns=(
            ("permit_inspections", "scheduled_date"),
        ),
    ),
    Migration(
        version="0003",
        name="item_fee_formulas",
        up="ALTER TABLE permit_uses ADD COLUMN IF NOT EXISTS fee_formula TEXT NOT NULL DEFAULT '';",
    ),
    TextToCents(version="0004", name="permit_amounts_in_cents", amounts=(
        OldAmount(
            "permit_uses", "fee_amount",
            (
                ("fee_amount_cents", "BIGINT CHECK (fee_amount_cents >= 0)"),  # empty when the city works it out
                ("fee_is_yearly", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ),
            _listed_fee, words_to="fee_note",
        ),
        OldAmount("permits", "fee_amount", (("fee_amount_cents", "BIGINT CHECK (fee_amount_cents >= 0)"),), _quoted_fee, ask=False),
        OldAmount(
            "permits", "estimated_value", (("estimated_value_cents", "BIGINT CHECK (estimated_value_cents >= 0)"),),
            _estimated_value, ask=False,
        ),
        OldAmount(
            "contractor_licenses", "bond_amount", (("bond_amount_cents", "BIGINT CHECK (bond_amount_cents >= 0)"),),
            one_amount("bond_amount_cents"),
        ),
    )),
    # A permit names its parcel, and a payment the fee it pays, only where they exist.
    Migration(version="0005", name="parcel_and_paid_fee_references", up=_add_references, repeat_on_restore=True),
    Migration(
        version="0006",
        name="status_before_revocation",
        up="""
        ALTER TABLE permits ADD CONSTRAINT permits_revoked_from_status_allowed CHECK (revoked_from_status IN (
            '', 'draft', 'submitted', 'under_review', 'needs_info', 'approved', 'issued', 'denied',
            'closed', 'withdrawn', 'revoked', 'expired', 'cancelled'
        ));
        """,
    ),
    # Licensing was a module of its own. Where it was off, its pages stay off.
    Migration(
        version="0007",
        name="licensing_is_part_of_permits",
        up=lambda conn: fold_module(conn, "licensing", into="permits", features=("contractors", "compliance_programs", "renewals")),
        repeat_on_restore=True,
    ),
)
