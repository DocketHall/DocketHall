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
"""Changes to the permit tables of cities that already exist. The numbers go on after those folded into ``TABLES``."""
from ...schema_changes.migration import Migration

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        "0008",
        "escrow_charge",
        """
        ALTER TABLE permit_fee_entries DROP CONSTRAINT permit_fee_entries_entry_type_allowed;
        ALTER TABLE permit_fee_entries ADD CONSTRAINT permit_fee_entries_entry_type_allowed CHECK (entry_type IN (
            'fee', 'payment', 'refund', 'waiver', 'escrow_deposit', 'escrow_refund', 'escrow_charge', 'adjustment'
        ));
        ALTER TABLE permit_fee_entries ADD COLUMN invoice_date DATE;
        """,
    ),
    Migration(
        "0009",
        "agency_approvals",
        """
        CREATE TABLE permit_agency_approvals (
            id              BIGSERIAL PRIMARY KEY,
            permit_id       BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
            agency          TEXT NOT NULL,
            is_required     BOOLEAN NOT NULL DEFAULT TRUE,
            received_on     DATE,
            approval_number TEXT NOT NULL DEFAULT '',
            expires_on      DATE,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE UNIQUE INDEX permit_agency_approvals_agency_idx ON permit_agency_approvals (permit_id, lower(agency));
        ALTER TABLE permit_portal_settings ADD COLUMN outside_agencies JSONB NOT NULL DEFAULT '[]'::jsonb;
        """,
    ),
    Migration(
        "0010",
        "conditions",
        """
        CREATE TABLE permit_conditions (
            id              BIGSERIAL PRIMARY KEY,
            permit_id       BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
            kind            TEXT NOT NULL DEFAULT 'condition'
                CONSTRAINT permit_conditions_kind_allowed CHECK (kind IN ('condition', 'recording')),
            description     TEXT NOT NULL,
            hold_step       TEXT NOT NULL DEFAULT 'issued'
                CONSTRAINT permit_conditions_hold_step_allowed CHECK (hold_step IN ('issued', 'closed', 'none')),
            met_on          DATE,
            document_number TEXT NOT NULL DEFAULT '',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX permit_conditions_permit_idx ON permit_conditions (permit_id, id);
        """,
    ),
    Migration(
        "0011",
        "as_built_criteria",
        """
        -- Empty: a type that requires an as-built drawing always does, as before.
        ALTER TABLE permit_types ADD COLUMN as_built_criteria JSONB NOT NULL DEFAULT '[]'::jsonb;
        -- Null until staff decide which criteria the project meets.
        ALTER TABLE permits ADD COLUMN as_built_criteria_met JSONB;
        """,
    ),
    Migration(
        "0012",
        "item_questions",
        """
        -- Asked after the questions of the item's category, which stay where they are.
        ALTER TABLE permit_uses ADD COLUMN custom_fields JSONB NOT NULL DEFAULT '[]'::jsonb;
        """,
    ),
    Migration(
        "0013",
        "who_does_the_work",
        """
        ALTER TABLE permits ADD COLUMN performed_by TEXT NOT NULL DEFAULT ''
            CONSTRAINT permits_performed_by_allowed CHECK (performed_by IN ('', 'contractor', 'owner'));
        ALTER TABLE permit_types ADD COLUMN contractor_registration TEXT NOT NULL DEFAULT 'not_needed'
            CONSTRAINT permit_types_contractor_registration_allowed CHECK (contractor_registration IN ('not_needed', 'warn', 'required'));
        """,
    ),
)
