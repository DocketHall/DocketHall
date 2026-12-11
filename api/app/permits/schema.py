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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Permits database schema, constants, and seed bootstrap."""
from datetime import date, timedelta
import json
import os

from ..db import pool

PERMIT_STATUSES = ("draft", "submitted", "under_review", "needs_info", "approved", "issued", "denied", "closed")
PAYMENT_STATUSES = ("unpaid", "paid", "waived")
WORKFLOW_STATUSES = ("pending", "in_progress", "approved", "revisions_required", "na")
INSPECTION_RESULTS = ("scheduled", "passed", "failed", "partial", "cancelled")

DEFAULT_WORKFLOW_TEMPLATE = [
    {"step_name": "Zoning Tech Completeness Check", "department": "Zoning", "assigned_to": ""},
    {"step_name": "Planner / Engineer Review", "department": "Planning & Engineering", "assigned_to": ""},
    {"step_name": "Final Staff Approval", "department": "Permits", "assigned_to": ""},
]
DEFAULT_LICENSE_WORKFLOW_TEMPLATE = [
    {"step_name": "Staff Review & Approval", "department": "Permits", "assigned_to": ""},
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS permit_portal_settings (
    id                      INTEGER PRIMARY KEY CHECK (id = 1),
    general_instructions    TEXT NOT NULL DEFAULT '',
    required_documents_note TEXT NOT NULL DEFAULT '',
    fee_schedule_url        TEXT NOT NULL DEFAULT '',
    fee_schedule_label      TEXT NOT NULL DEFAULT '',
    payment_instructions    TEXT NOT NULL DEFAULT '',
    payment_url             TEXT NOT NULL DEFAULT '',
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE permit_portal_settings ADD COLUMN IF NOT EXISTS ledger_config JSONB NOT NULL DEFAULT '{}'::jsonb;
CREATE TABLE IF NOT EXISTS permit_types (
    id              BIGSERIAL PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,
    description     TEXT NOT NULL DEFAULT '',
    sort_order      INTEGER NOT NULL DEFAULT 0,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    kind            TEXT NOT NULL DEFAULT 'construction',
    expiration_rule TEXT NOT NULL DEFAULT 'none',
    required_fields   JSONB NOT NULL DEFAULT '["property_address"]'::jsonb,
    custom_fields     JSONB NOT NULL DEFAULT '[]'::jsonb,
    workflow_template JSONB NOT NULL DEFAULT '[]'::jsonb,
    pricing_mode      TEXT NOT NULL DEFAULT 'quote_required',
    base_fee_cents    INTEGER,
    state_surcharge_cents INTEGER NOT NULL DEFAULT 0,
    auto_issue_on_payment BOOLEAN NOT NULL DEFAULT FALSE,
    requires_as_built BOOLEAN NOT NULL DEFAULT FALSE,
    as_built_requirements_text TEXT NOT NULL DEFAULT '',
    as_built_approver_role TEXT NOT NULL DEFAULT 'city_engineer'
);
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'construction';
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS expiration_rule TEXT NOT NULL DEFAULT 'none';
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS required_fields JSONB NOT NULL DEFAULT '["property_address"]'::jsonb;
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS custom_fields JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS workflow_template JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS pricing_mode TEXT NOT NULL DEFAULT 'quote_required';
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS base_fee_cents INTEGER;
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS state_surcharge_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS auto_issue_on_payment BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS requires_as_built BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS as_built_requirements_text TEXT NOT NULL DEFAULT '';
ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS as_built_approver_role TEXT NOT NULL DEFAULT 'city_engineer';
CREATE TABLE IF NOT EXISTS permit_uses (
    id              BIGSERIAL PRIMARY KEY,
    permit_type_id  BIGINT NOT NULL REFERENCES permit_types(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    fee_amount      TEXT NOT NULL DEFAULT '',
    requires_plans  BOOLEAN NOT NULL DEFAULT FALSE,
    requires_coi    BOOLEAN NOT NULL DEFAULT FALSE,
    requires_survey BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    gl_account_code TEXT NOT NULL DEFAULT '',
    UNIQUE (permit_type_id, name)
);
ALTER TABLE permit_uses ADD COLUMN IF NOT EXISTS gl_account_code TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS permit_uses_type_idx ON permit_uses(permit_type_id, sort_order, id);
CREATE TABLE IF NOT EXISTS permits (
    id                  BIGSERIAL PRIMARY KEY,
    permit_number       TEXT NOT NULL UNIQUE,
    applicant_user_id   BIGINT REFERENCES users(id) ON DELETE SET NULL,
    applicant_username  TEXT NOT NULL DEFAULT '',
    permit_type_id      BIGINT REFERENCES permit_types(id) ON DELETE SET NULL,
    permit_use_id       BIGINT REFERENCES permit_uses(id) ON DELETE SET NULL,
    permit_type_name    TEXT NOT NULL DEFAULT '',
    permit_use_name     TEXT NOT NULL DEFAULT '',
    applicant_name      TEXT NOT NULL DEFAULT '',
    applicant_email     TEXT NOT NULL DEFAULT '',
    applicant_phone     TEXT NOT NULL DEFAULT '',
    property_address    TEXT NOT NULL DEFAULT '',
    building_name       TEXT NOT NULL DEFAULT '',
    suite_name          TEXT NOT NULL DEFAULT '',
    parcel_id           TEXT NOT NULL DEFAULT '',
    owner_name          TEXT NOT NULL DEFAULT '',
    contractor_id       BIGINT,
    contractor_name     TEXT NOT NULL DEFAULT '',
    contractor_license  TEXT NOT NULL DEFAULT '',
    project_description TEXT NOT NULL DEFAULT '',
    estimated_value     TEXT NOT NULL DEFAULT '',
    accepted_terms      BOOLEAN NOT NULL DEFAULT FALSE,
    status              TEXT NOT NULL DEFAULT 'submitted',
    fee_amount          TEXT NOT NULL DEFAULT '',
    payment_status      TEXT NOT NULL DEFAULT 'unpaid',
    review_notes        TEXT NOT NULL DEFAULT '',
    reviewed_by         TEXT NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    issued_at           TIMESTAMPTZ,
    expires_at          DATE,
    permit_kind         TEXT NOT NULL DEFAULT 'construction',
    renewed_from_id     BIGINT REFERENCES permits(id) ON DELETE SET NULL,
    project_name        TEXT NOT NULL DEFAULT '',
    custom_data         JSONB NOT NULL DEFAULT '{}'::jsonb,
    planning_data       JSONB NOT NULL DEFAULT '{}'::jsonb,
    as_built_status     TEXT NOT NULL DEFAULT 'not_required',
    as_built_approved_by TEXT NOT NULL DEFAULT '',
    as_built_approved_at TIMESTAMPTZ
);
ALTER TABLE permits ADD COLUMN IF NOT EXISTS expires_at DATE;
ALTER TABLE permits ADD COLUMN IF NOT EXISTS permit_kind TEXT NOT NULL DEFAULT 'construction';
ALTER TABLE permits ADD COLUMN IF NOT EXISTS renewed_from_id BIGINT REFERENCES permits(id) ON DELETE SET NULL;
ALTER TABLE permits ADD COLUMN IF NOT EXISTS project_name TEXT NOT NULL DEFAULT '';
ALTER TABLE permits ADD COLUMN IF NOT EXISTS custom_data JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE permits ADD COLUMN IF NOT EXISTS planning_data JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE permits ADD COLUMN IF NOT EXISTS contractor_id BIGINT;
ALTER TABLE permits ADD COLUMN IF NOT EXISTS as_built_status TEXT NOT NULL DEFAULT 'not_required';
ALTER TABLE permits ADD COLUMN IF NOT EXISTS as_built_approved_by TEXT NOT NULL DEFAULT '';
ALTER TABLE permits ADD COLUMN IF NOT EXISTS as_built_approved_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS permits_user_idx ON permits(applicant_user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS permits_status_idx ON permits(status, created_at DESC);
CREATE INDEX IF NOT EXISTS permits_contractor_idx ON permits(contractor_id);
CREATE TABLE IF NOT EXISTS permit_documents (
    id            BIGSERIAL PRIMARY KEY,
    permit_id     BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    doc_category  TEXT NOT NULL DEFAULT 'Other',
    title         TEXT NOT NULL DEFAULT '',
    filename      TEXT NOT NULL,
    content_type  TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes    BIGINT NOT NULL DEFAULT 0,
    sha256        TEXT NOT NULL DEFAULT '',
    object_key    TEXT NOT NULL,
    uploaded_by     TEXT NOT NULL DEFAULT '',
    inspection_id   BIGINT,
    revision_round  INTEGER NOT NULL DEFAULT 1,
    is_superseded   BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE permit_documents ADD COLUMN IF NOT EXISTS inspection_id BIGINT;
ALTER TABLE permit_documents ADD COLUMN IF NOT EXISTS revision_round INTEGER NOT NULL DEFAULT 1;
ALTER TABLE permit_documents ADD COLUMN IF NOT EXISTS is_superseded BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS permit_documents_permit_idx ON permit_documents(permit_id, id);
CREATE TABLE IF NOT EXISTS permit_watchers (
    permit_id  BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    added_by   TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (permit_id, user_id)
);
CREATE INDEX IF NOT EXISTS permit_watchers_permit_idx ON permit_watchers(permit_id);
CREATE TABLE IF NOT EXISTS permit_activity_log (
    id              BIGSERIAL PRIMARY KEY,
    permit_id       BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    action          TEXT NOT NULL,
    actor_username  TEXT NOT NULL DEFAULT '',
    note            TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS permit_activity_permit_idx ON permit_activity_log(permit_id, id);
CREATE TABLE IF NOT EXISTS permit_links (
    id               BIGSERIAL PRIMARY KEY,
    source_permit_id BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    target_permit_id BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    link_type        TEXT NOT NULL DEFAULT 'related',
    notes            TEXT NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_permit_id, target_permit_id, link_type)
);
CREATE INDEX IF NOT EXISTS permit_links_source_idx ON permit_links(source_permit_id);
CREATE INDEX IF NOT EXISTS permit_links_target_idx ON permit_links(target_permit_id);
ALTER TABLE permits ADD COLUMN IF NOT EXISTS building_name TEXT NOT NULL DEFAULT '';
ALTER TABLE permits ADD COLUMN IF NOT EXISTS suite_name TEXT NOT NULL DEFAULT '';
ALTER TABLE permits ADD COLUMN IF NOT EXISTS owner_name TEXT NOT NULL DEFAULT '';
ALTER TABLE permits ADD COLUMN IF NOT EXISTS assigned_to TEXT NOT NULL DEFAULT '';
ALTER TABLE permits ADD COLUMN IF NOT EXISTS closed_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS permit_parcels (
    id            BIGSERIAL PRIMARY KEY,
    parcel_id     TEXT NOT NULL UNIQUE,
    address       TEXT NOT NULL DEFAULT '',
    building_name TEXT NOT NULL DEFAULT '',
    suite_name    TEXT NOT NULL DEFAULT '',
    owner_name    TEXT NOT NULL DEFAULT '',
    lot           TEXT NOT NULL DEFAULT '',
    block           TEXT NOT NULL DEFAULT '',
    section         TEXT NOT NULL DEFAULT '',
    notes           TEXT NOT NULL DEFAULT '',
    latitude        DOUBLE PRECISION,
    longitude       DOUBLE PRECISION,
    zoning_district TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE permit_parcels ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION;
ALTER TABLE permit_parcels ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;
ALTER TABLE permit_parcels ADD COLUMN IF NOT EXISTS zoning_district TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS property_surveys (
    id            BIGSERIAL PRIMARY KEY,
    property_id   BIGINT NOT NULL REFERENCES permit_parcels(id) ON DELETE CASCADE,
    permit_id     BIGINT REFERENCES permits(id) ON DELETE SET NULL,
    survey_type   TEXT NOT NULL DEFAULT 'other',
    survey_date   DATE,
    surveyor_name TEXT NOT NULL DEFAULT '',
    filename      TEXT NOT NULL DEFAULT '',
    content_type  TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes    BIGINT NOT NULL DEFAULT 0,
    object_key    TEXT NOT NULL DEFAULT '',
    notes         TEXT NOT NULL DEFAULT '',
    uploaded_by   TEXT NOT NULL DEFAULT '',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS property_surveys_prop_idx ON property_surveys(property_id, id DESC);
CREATE TABLE IF NOT EXISTS permit_workflow_steps (
    id           BIGSERIAL PRIMARY KEY,
    permit_id    BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    step_name    TEXT NOT NULL,
    department   TEXT NOT NULL DEFAULT '',
    assigned_to  TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'pending',
    notes        TEXT NOT NULL DEFAULT '',
    completed_at TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS permit_workflow_permit_idx ON permit_workflow_steps(permit_id, id);
CREATE TABLE IF NOT EXISTS permit_inspections (
    id               BIGSERIAL PRIMARY KEY,
    permit_id        BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    inspection_type  TEXT NOT NULL,
    scheduled_date   TEXT NOT NULL DEFAULT '',
    requested_window TEXT NOT NULL DEFAULT '',
    inspector        TEXT NOT NULL DEFAULT '',
    result           TEXT NOT NULL DEFAULT 'scheduled',
    notes            TEXT NOT NULL DEFAULT '',
    checklist        JSONB NOT NULL DEFAULT '[]'::jsonb,
    signature_data   TEXT NOT NULL DEFAULT '',
    signed_by        TEXT NOT NULL DEFAULT '',
    completed_at     TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE permit_inspections ADD COLUMN IF NOT EXISTS requested_window TEXT NOT NULL DEFAULT '';
ALTER TABLE permit_inspections ADD COLUMN IF NOT EXISTS checklist JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE permit_inspections ADD COLUMN IF NOT EXISTS signature_data TEXT NOT NULL DEFAULT '';
ALTER TABLE permit_inspections ADD COLUMN IF NOT EXISTS signed_by TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS permit_inspections_permit_idx ON permit_inspections(permit_id, id);
CREATE TABLE IF NOT EXISTS permit_messages (
    id              BIGSERIAL PRIMARY KEY,
    permit_id       BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    sender_username TEXT NOT NULL DEFAULT '',
    sender_role     TEXT NOT NULL DEFAULT '',
    is_internal     BOOLEAN NOT NULL DEFAULT FALSE,
    body            TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS permit_messages_permit_idx ON permit_messages(permit_id, id);
CREATE TABLE IF NOT EXISTS contractor_licenses (
    id                   BIGSERIAL PRIMARY KEY,
    license_number       TEXT NOT NULL UNIQUE,
    business_name        TEXT NOT NULL,
    license_type         TEXT NOT NULL DEFAULT 'General Contractor',
    contact_name         TEXT NOT NULL DEFAULT '',
    email                TEXT NOT NULL DEFAULT '',
    phone                TEXT NOT NULL DEFAULT '',
    address              TEXT NOT NULL DEFAULT '',
    license_expires_at   DATE,
    insurance_carrier    TEXT NOT NULL DEFAULT '',
    insurance_policy_no  TEXT NOT NULL DEFAULT '',
    insurance_expires_at DATE,
    bond_amount          TEXT NOT NULL DEFAULT '',
    bond_expires_at      DATE,
    status               TEXT NOT NULL DEFAULT 'active',
    notes                TEXT NOT NULL DEFAULT '',
    coi_filename         TEXT NOT NULL DEFAULT '',
    coi_content_type     TEXT NOT NULL DEFAULT '',
    coi_size_bytes       BIGINT NOT NULL DEFAULT 0,
    coi_object_key       TEXT NOT NULL DEFAULT '',
    user_id              BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE contractor_licenses ADD COLUMN IF NOT EXISTS coi_filename TEXT NOT NULL DEFAULT '';
ALTER TABLE contractor_licenses ADD COLUMN IF NOT EXISTS coi_content_type TEXT NOT NULL DEFAULT '';
ALTER TABLE contractor_licenses ADD COLUMN IF NOT EXISTS coi_size_bytes BIGINT NOT NULL DEFAULT 0;
ALTER TABLE contractor_licenses ADD COLUMN IF NOT EXISTS coi_object_key TEXT NOT NULL DEFAULT '';
ALTER TABLE contractor_licenses ADD COLUMN IF NOT EXISTS user_id BIGINT REFERENCES users(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS contractor_licenses_user_idx ON contractor_licenses(user_id);
CREATE INDEX IF NOT EXISTS contractor_licenses_status_idx ON contractor_licenses(status, business_name);
CREATE TABLE IF NOT EXISTS contractor_documents (
    id             BIGSERIAL PRIMARY KEY,
    contractor_id  BIGINT NOT NULL REFERENCES contractor_licenses(id) ON DELETE CASCADE,
    doc_category   TEXT NOT NULL DEFAULT 'Certificate of Insurance',
    title          TEXT NOT NULL DEFAULT '',
    filename       TEXT NOT NULL,
    content_type   TEXT NOT NULL DEFAULT '',
    size_bytes     BIGINT NOT NULL DEFAULT 0,
    object_key     TEXT NOT NULL,
    uploaded_by    TEXT NOT NULL DEFAULT '',
    revision_round INTEGER NOT NULL DEFAULT 1,
    is_superseded  BOOLEAN NOT NULL DEFAULT FALSE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS contractor_documents_cid_idx ON contractor_documents(contractor_id, id);
CREATE TABLE IF NOT EXISTS permit_fee_entries (
    id               BIGSERIAL PRIMARY KEY,
    permit_id        BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    entry_type       TEXT NOT NULL DEFAULT 'fee',
    description      TEXT NOT NULL,
    amount_cents     INTEGER NOT NULL DEFAULT 0,
    payment_method   TEXT NOT NULL DEFAULT '',
    reference_number TEXT NOT NULL DEFAULT '',
    recorded_by      TEXT NOT NULL DEFAULT '',
    notes            TEXT NOT NULL DEFAULT '',
    category         TEXT NOT NULL DEFAULT 'other',
    status           TEXT NOT NULL DEFAULT 'unpaid',
    invoice_ref      TEXT NOT NULL DEFAULT '',
    paid_at          TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE permit_fee_entries ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'other';
ALTER TABLE permit_fee_entries ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'unpaid';
ALTER TABLE permit_fee_entries ADD COLUMN IF NOT EXISTS invoice_ref TEXT NOT NULL DEFAULT '';
ALTER TABLE permit_fee_entries ADD COLUMN IF NOT EXISTS paid_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS permit_fee_entries_permit_idx ON permit_fee_entries(permit_id, id);
CREATE TABLE IF NOT EXISTS recurring_compliance_programs (
    id                   BIGSERIAL PRIMARY KEY,
    program_type         TEXT NOT NULL DEFAULT 'Rental Housing',
    property_address     TEXT NOT NULL,
    parcel_id            TEXT NOT NULL DEFAULT '',
    unit_count           INTEGER NOT NULL DEFAULT 1,
    owner_name           TEXT NOT NULL DEFAULT '',
    local_agent_name     TEXT NOT NULL DEFAULT '',
    local_agent_phone    TEXT NOT NULL DEFAULT '',
    local_agent_email    TEXT NOT NULL DEFAULT '',
    cycle_months         INTEGER NOT NULL DEFAULT 12,
    last_inspected_date  DATE,
    next_inspection_date DATE,
    last_result          TEXT NOT NULL DEFAULT 'pending',
    inspector            TEXT NOT NULL DEFAULT '',
    certificate_number   TEXT NOT NULL DEFAULT '',
    status               TEXT NOT NULL DEFAULT 'active',
    notes                TEXT NOT NULL DEFAULT '',
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS recurring_comp_next_idx ON recurring_compliance_programs(status, next_inspection_date);
"""

_DEFAULT_PORTAL_SETTINGS = {
    "general_instructions": (
        "Each permit requires the applicant to complete all required information fields and upload "
        "copies of plans and other required documentation. Please ensure you have all required "
        "information and documents ready to upload prior to beginning the online application process. "
        "Applications submitted without required documentation may delay review or be returned."
    ),
    "required_documents_note": (
        "1. Contractor Registration & COI: Contractors must be registered with the City with a current "
        "Certificate of Insurance on file (include the City as additionally insured; all contractors must hold a valid state license).\n"
        "2. Design Plans: Provide before and after design plans when appropriate.\n"
        "3. Land surveys or photos may be needed for some permit types."
    ),
    "fee_schedule_url": os.environ.get("DEFAULT_FEE_SCHEDULE_URL", ""),
    "fee_schedule_label": os.environ.get("DEFAULT_FEE_SCHEDULE_LABEL", ""),
    "payment_instructions": (
        "Payment may be made online via the City website payment portal or at City Hall once "
        "your application is reviewed and fees are assessed."
    ),
    "payment_url": "",
}

_SEED_CATALOG: list[tuple[str, str, list[tuple[str, bool, bool, bool]]]] = [
    ("Conditional Use Permit", "Conditional use review applications.", [
        ("Home Occupation", False, False, False),
        ("Land Disturbance (greater than 400 sq ft or more than 50 cubic yds)", True, True, True),
        ("Land Disturbance (slopes toward a lake, pond, wetland, watercourse)", True, True, True),
        ("Solar Energy System", True, True, True),
        ("Swimming Pool", True, True, True),
        ("Tennis / Pickleball / Sports Courts", True, True, True),
    ]),
    ("Plumbing Permit", "Plumbing installations and alterations.", [
        ("Tub, Dishwasher, Garbage Disposal, Shower, Roof Drain, etc", False, True, False),
    ]),
    ("Sewer and Water Permit", "Municipal sewer and water connections.", [
        ("Sewer and Water Permit", True, True, True),
    ]),
    ("Variance Application", "Zoning variance requests.", [
        ("Variance Application", True, False, True),
    ]),
    ("Zoning and Conditional Use Permit", "General zoning and CUP applications.", [
        ("General", True, False, True),
    ]),
    ("Animal", "Animal keeping licenses.", [
        ("Chicken License", False, False, True),
        ("Dog License", False, False, False),
        ("Pig License", False, False, True),
    ]),
    ("Building Permit", "Residential and commercial building projects.", [
        ("Fence (over 7 feet)", True, True, True),
        ("General", True, True, True),
        ("Home Demolition", True, True, True),
        ("Interior Remodel", True, True, False),
        ("New Home", True, True, True),
        ("Reroof", False, True, False),
        ("Residential Addition", True, True, True),
        ("Residential Deck", True, True, True),
        ("Residential Garage", True, True, True),
        ("Residential Porch", True, True, True),
        ("Residential Shed", True, True, True),
        ("Window Replacement", False, True, False),
    ]),
    ("Zoning Permit", "Zoning compliance permits.", [
        ("Beach Sand Replacement", False, True, True),
        ("Decks / Platforms (less than 30 inches above grade or attached to structure with frost ftg)", True, True, True),
        ("Driveway / Sidewalk / Patio (area greater than 100 sq ft)", True, True, True),
        ("Fence (over 7 feet)", True, True, True),
        ("Fence (under 7 feet)", False, False, True),
        ("Land Disturbance (greater than 110 sq ft / 50 cubic yds)", True, True, True),
        ("Retaining Walls", True, True, True),
        ("Sheds (144 sq feet)", False, False, True),
        ("Stairs / Lifts to Lake or Body of Water", True, True, True),
    ]),
    ("Right of Way Permit", "Right-of-way and excavation work.", [
        ("Excavation Permit", True, True, True),
    ]),
    ("Recreational", "Public property limited access licenses.", [
        ("Public Property Access Limited License - Construction (including demolition)", True, True, True),
        ("Public Property Access Limited License - Landscaping (including excavating, filling, grading, tree work)", True, True, True),
    ]),
    ("Mechanical Permit", "HVAC, boilers, fireplaces, and mechanical equipment.", [
        ("A/C, Boilers, Fireplace, Hot Water Heater, Furnace, etc", False, True, False),
    ]),
]


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(424244)")
        conn.execute(SCHEMA)
        existing_settings = conn.execute(
            "SELECT id FROM permit_portal_settings WHERE id = 1"
        ).fetchone()
        if not existing_settings:
            conn.execute(
                "INSERT INTO permit_portal_settings "
                "(id, general_instructions, required_documents_note, fee_schedule_url, "
                " fee_schedule_label, payment_instructions, payment_url) "
                "VALUES (1, %s, %s, %s, %s, %s, %s)",
                (
                    _DEFAULT_PORTAL_SETTINGS["general_instructions"],
                    _DEFAULT_PORTAL_SETTINGS["required_documents_note"],
                    _DEFAULT_PORTAL_SETTINGS["fee_schedule_url"],
                    _DEFAULT_PORTAL_SETTINGS["fee_schedule_label"],
                    _DEFAULT_PORTAL_SETTINGS["payment_instructions"],
                    _DEFAULT_PORTAL_SETTINGS["payment_url"],
                ),
            )
        for t_idx, (t_name, t_desc, uses) in enumerate(_SEED_CATALOG):
            conn.execute(
                "INSERT INTO permit_types (name, description, sort_order) "
                "VALUES (%s, %s, %s) ON CONFLICT (name) DO NOTHING",
                (t_name, t_desc, t_idx + 1),
            )
            t_id = conn.execute(
                "SELECT id FROM permit_types WHERE name = %s", (t_name,)
            ).fetchone()[0]
            for u_idx, (u_name, req_plans, _req_coi, req_survey) in enumerate(uses):
                conn.execute(
                    "INSERT INTO permit_uses "
                    "(permit_type_id, name, requires_plans, requires_coi, requires_survey, sort_order) "
                    "VALUES (%s, %s, %s, FALSE, %s, %s) "
                    "ON CONFLICT (permit_type_id, name) DO NOTHING",
                    (t_id, u_name, req_plans, req_survey, u_idx + 1),
                )

        # Seed an example annual non-zoning permit type if not already present
        conn.execute(
            "INSERT INTO permit_types (name, description, sort_order, kind, expiration_rule, required_fields) "
            "VALUES ('Small Craft Permits', 'Annual beach kayak/canoe rack & small craft permits.', %s, 'annual_license', 'calendar_year', '[\"applicant_email\", \"applicant_phone\"]'::jsonb) "
            "ON CONFLICT (name) DO NOTHING",
            (len(_SEED_CATALOG) + 1,),
        )
        sc_id = conn.execute(
            "SELECT id FROM permit_types WHERE name = 'Small Craft Permits'"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO permit_uses "
            "(permit_type_id, name, fee_amount, requires_plans, requires_coi, requires_survey, sort_order) "
            "VALUES (%s, 'Kayak / Canoe Beach Rack (Annual)', '$50.00', FALSE, FALSE, FALSE, 1) "
            "ON CONFLICT (permit_type_id, name) DO NOTHING",
            (sc_id,),
        )
        # Seed Birchwood-specific permit types, checklists, and survey guidance
        is_birchwood = os.environ.get("SEED_CITY_PROFILE", "").strip().lower() == "birchwood"
        if not is_birchwood and conn.execute("SELECT to_regclass('agenda_preferences')").fetchone()[0]:
            ct_row = conn.execute("SELECT city_title FROM agenda_preferences WHERE id = 1").fetchone()
            is_birchwood = bool(ct_row and "birchwood" in str(ct_row[0] or "").lower())
        if is_birchwood:
            conn.execute(
                "UPDATE permit_portal_settings SET payment_url = %s, updated_at = now() "
                "WHERE id = 1 AND COALESCE(payment_url, '') = ''",
                ("https://secure.cpteller.com/terminal/portal/?op=hC2VCz6fryXG",),
            )
            from .models import (
                ESCROW_REFUND_CUSTOM_FIELDS,
                HOME_OCCUPANCY_CUSTOM_FIELDS,
                ROW_FRANCHISEE_CUSTOM_FIELDS,
                VACANT_BUILDING_CUSTOM_FIELDS,
                VARIANCE_CUSTOM_FIELDS,
            )
            conn.execute(
                "UPDATE permit_types SET custom_fields = %s::jsonb "
                "WHERE name = 'Variance Application' AND (custom_fields IS NULL OR custom_fields = '[]'::jsonb)",
                (json.dumps(VARIANCE_CUSTOM_FIELDS),),
            )
            row_pt = conn.execute(
                "SELECT id FROM permit_types WHERE name = 'Right of Way Permit'"
            ).fetchone()
            if row_pt:
                conn.execute(
                    "INSERT INTO permit_uses "
                    "(permit_type_id, name, requires_plans, requires_coi, requires_survey, sort_order) "
                    "VALUES (%s, 'ROW Franchisee Registration', TRUE, FALSE, FALSE, 2) "
                    "ON CONFLICT (permit_type_id, name) DO NOTHING",
                    (row_pt[0],),
                )
                conn.execute(
                    "UPDATE permit_types SET custom_fields = %s::jsonb "
                    "WHERE id = %s AND (custom_fields IS NULL OR custom_fields = '[]'::jsonb)",
                    (json.dumps(ROW_FRANCHISEE_CUSTOM_FIELDS), row_pt[0]),
                )

            birchwood_extra_permits = [
                (
                    "Vacant Building Registration",
                    "Annual registration and safety contact filing for vacant buildings.",
                    "annual_license",
                    "calendar_year",
                    ["applicant_email", "applicant_phone", "property_address", "owner_name"],
                    VACANT_BUILDING_CUSTOM_FIELDS,
                    [("Vacant Building Registration (Annual)", False, False, False)],
                ),
                (
                    "Home Occupancy Permit",
                    "Home occupation compliance checklist and zoning review.",
                    "construction",
                    "none",
                    ["applicant_email", "applicant_phone", "property_address", "owner_name"],
                    HOME_OCCUPANCY_CUSTOM_FIELDS,
                    [("Home Occupancy Checklist & Permit", False, False, False)],
                ),
                (
                    "Escrow Refund Request",
                    "Request release of a permit or zoning escrow deposit after final inspection.",
                    "construction",
                    "none",
                    ["applicant_email", "applicant_phone", "property_address", "owner_name"],
                    ESCROW_REFUND_CUSTOM_FIELDS,
                    [("Permit Escrow Refund Request", False, False, False)],
                ),
            ]
            base_order = len(_SEED_CATALOG) + 2
            for idx, (pt_name, pt_desc, pt_kind, pt_exp, pt_req, pt_cf, pt_uses) in enumerate(birchwood_extra_permits):
                conn.execute(
                    "INSERT INTO permit_types "
                    "(name, description, sort_order, kind, expiration_rule, required_fields, custom_fields) "
                    "VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb) "
                    "ON CONFLICT (name) DO NOTHING",
                    (pt_name, pt_desc, base_order + idx, pt_kind, pt_exp, json.dumps(pt_req), json.dumps(pt_cf)),
                )
                pt_id = conn.execute(
                    "SELECT id FROM permit_types WHERE name = %s", (pt_name,)
                ).fetchone()[0]
                for u_idx, (u_name, req_plans, _req_coi, req_survey) in enumerate(pt_uses):
                    conn.execute(
                        "INSERT INTO permit_uses "
                        "(permit_type_id, name, requires_plans, requires_coi, requires_survey, sort_order) "
                        "VALUES (%s, %s, %s, FALSE, %s, %s) "
                        "ON CONFLICT (permit_type_id, name) DO NOTHING",
                        (pt_id, u_name, req_plans, req_survey, u_idx + 1),
                    )

            birchwood_survey_note = (
                "1. Contractor Registration & COI: Contractors must be registered with the City with a current "
                "Certificate of Insurance on file (include the City as additionally insured; all contractors must hold a valid state license).\n"
                "2. Design Plans: Provide before and after design plans when appropriate.\n"
                "3. Survey Requirements: Permits marked as requiring a survey (new homes, additions, decks, "
                "retaining walls, driveways/patios over 100 sq ft, sheds, fences, variances, and shoreline work) "
                "must include a certified boundary/as-built survey showing lot lines, setbacks, structure dimensions, "
                "impervious surface calculations, and existing/proposed elevations."
            )
            migrated_coi = conn.execute(
                "UPDATE permit_portal_settings SET required_documents_note = %s "
                "WHERE id = 1 AND required_documents_note LIKE '1. Certificate of Insurance from your Contractor%%' "
                "RETURNING id",
                (birchwood_survey_note,),
            ).fetchone()
            if migrated_coi:
                conn.execute("UPDATE permit_uses SET requires_coi = FALSE WHERE requires_coi = TRUE")

        if conn.execute("SELECT COUNT(*) FROM contractor_licenses").fetchone()[0] == 0:
            today = date.today()
            next_year = (today + timedelta(days=365)).isoformat()
            six_mos = (today + timedelta(days=180)).isoformat()
            past_exp = (today - timedelta(days=30)).isoformat()
            for row in (
                (
                    "MN-GC-40821", "Northshore Builders LLC", "General Contractor",
                    "Alex Jensen", "permits@northshorebuilders.example", "(555) 234-5501",
                    "1200 County Road 12", next_year,
                    "Northland Mutual", "GL-884920", next_year, "$50,000", next_year, "active",
                    "Preferred residential & shoreline general contractor.",
                ),
                (
                    "MN-EL-21904", "Birchwood Electric Co.", "Electrical",
                    "Samira Patel", "dispatch@birchwoodelectric.example", "(555) 234-5502",
                    "445 Commerce Blvd", six_mos,
                    "Civic Shield Insurance", "EL-441022", six_mos, "$25,000", six_mos, "active",
                    "Master electrical license on file.",
                ),
                (
                    "MN-PL-10482", "Lakeside Plumbing & Heating", "Plumbing",
                    "Greg Miller", "office@lakesideplumbing.example", "(555) 234-5503",
                    "78 Riverview Dr", past_exp,
                    "Harbor Casualty", "PL-100931", past_exp, "$25,000", next_year, "expired",
                    "License & liability COI expired — requires renewal before permit issuance.",
                ),
            ):
                conn.execute(
                    "INSERT INTO contractor_licenses "
                    "(license_number, business_name, license_type, contact_name, email, phone, address, "
                    " license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
                    " bond_amount, bond_expires_at, status, notes) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (license_number) DO NOTHING",
                    row,
                )

        if conn.execute("SELECT COUNT(*) FROM recurring_compliance_programs").fetchone()[0] == 0:
            today = date.today()
            due_soon = (today + timedelta(days=20)).isoformat()
            past_ok = (today - timedelta(days=120)).isoformat()
            future_ok = (today + timedelta(days=245)).isoformat()
            overdue_d = (today - timedelta(days=15)).isoformat()
            past_yr = (today - timedelta(days=380)).isoformat()
            for row in (
                (
                    "Rental Housing", "312 Cedar Lane (4-Plex)", "12-030-21-01", 4,
                    "Cedar Properties LLC", "Morgan Lee", "(555) 234-6610", "morgan@cedarprops.example",
                    12, past_yr, due_soon, "passed", "Building Official", "RNT-2025-0014", "active",
                    "Annual 4-unit rental housing safety & egress inspection.",
                ),
                (
                    "Short-Term Rental (STR)", "108 Lakeshore Drive", "12-030-14-08", 1,
                    "Jordan Taylor", "Jordan Taylor", "(555) 234-6622", "jordan@lakeshorestr.example",
                    12, past_ok, future_ok, "passed", "Fire Marshal", "STR-2026-0007", "active",
                    "Verified smoke/CO alarms, posted parking rules, and emergency contact.",
                ),
                (
                    "Commercial Fire Safety", "500 Main Street", "12-030-05-02", 2,
                    "Main Street Mercantile", "Pat Alvarez", "(555) 234-6699", "pat@mainstreet.example",
                    12, past_yr, overdue_d, "conditional", "Fire Marshal", "", "active",
                    "Annual sprinkler, extinguisher, and exit signage inspection overdue.",
                ),
            ):
                conn.execute(
                    "INSERT INTO recurring_compliance_programs "
                    "(program_type, property_address, parcel_id, unit_count, owner_name, "
                    " local_agent_name, local_agent_phone, local_agent_email, cycle_months, "
                    " last_inspected_date, next_inspection_date, last_result, inspector, "
                    " certificate_number, status, notes) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    row,
                )

        # Clean up initial pre-expansion sample uses if no permits reference them
        conn.execute(
            "DELETE FROM permit_uses u WHERE u.name = ANY(%s) "
            "AND NOT EXISTS (SELECT 1 FROM permits p WHERE p.permit_use_id = u.id)",
            ([
                "Deck / Porch",
                "Fence",
                "Re-roofing / Siding / Windows",
                "Addition / Remodel",
                "Tub, Dishwasher, Garbage Disposal, Shower, Roof Drain, etc.",
            ],),
        )

        # Backfill workflow steps for existing open permits that have none yet
        open_no_wf = conn.execute(
            "SELECT p.id, p.status, p.permit_kind, pt.workflow_template "
            "FROM permits p "
            "LEFT JOIN permit_types pt ON pt.id = p.permit_type_id "
            "WHERE p.status IN ('submitted', 'under_review', 'needs_info') "
            "  AND NOT EXISTS (SELECT 1 FROM permit_workflow_steps w WHERE w.permit_id = p.id)"
        ).fetchall()
        for p_id, p_status, p_kind, raw_tpl in open_no_wf:
            steps = (
                [s for s in raw_tpl if isinstance(s, dict) and str(s.get("step_name") or "").strip()]
                if isinstance(raw_tpl, list) and len(raw_tpl) > 0
                else (DEFAULT_LICENSE_WORKFLOW_TEMPLATE if p_kind == "annual_license" else DEFAULT_WORKFLOW_TEMPLATE)
            )
            for idx, st in enumerate(steps):
                st_status = ("revisions_required" if p_status == "needs_info" else "in_progress") if idx == 0 else "pending"
                conn.execute(
                    "INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (p_id, str(st.get("step_name") or "").strip(), str(st.get("department") or "").strip(), str(st.get("assigned_to") or "").strip(), st_status),
                )
            if steps and str(steps[0].get("assigned_to") or "").strip():
                conn.execute(
                    "UPDATE permits SET assigned_to = %s WHERE id = %s AND assigned_to = ''",
                    (str(steps[0]["assigned_to"]).strip(), p_id),
                )

