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
"""The tables, first rows, samples and constants of permits."""
from typing import get_args
from typing import Any

from ...env import settings as env_settings
from ...db.rows import Conn
from .sample import add_demo_data as add_demo_data
from .values import FeeItemStatus, PermitKind, PermitPaymentStatus, PermitStatus

PERMIT_STATUSES = ("submitted", "under_review", "needs_info", "approved", "issued", "denied", "closed", "withdrawn")
PAYMENT_STATUSES = get_args(FeeItemStatus)
# Everything the permits table allows. The other values are not chosen by staff, but an old permit may be recorded with one.
STORED_PERMIT_STATUSES = get_args(PermitStatus)
STORED_PAYMENT_STATUSES = get_args(PermitPaymentStatus)
# Which permits wait for the city is written here only. In review: staff look at the application.
REVIEW_PERMIT_STATUSES = ("submitted", "under_review")
# The city has the next step: to decide, or to issue. The queue opens on these.
CITY_ACTION_PERMIT_STATUSES = (*REVIEW_PERMIT_STATUSES, "approved")
# Not decided. The wait for the applicant's answer counts towards the city's target for a decision.
UNDECIDED_PERMIT_STATUSES = (*REVIEW_PERMIT_STATUSES, "needs_info")
# Applicants may take back what they sent in until the permit is issued.
WITHDRAWABLE_PERMIT_STATUSES = (*UNDECIDED_PERMIT_STATUSES, "approved")
# A permit with one of these is over: it is not open work, and the applicant cannot add to it. Staff still can
# where records or money call for it. The web app keeps the same list in statuses.ts.
FINISHED_PERMIT_STATUSES = ("denied", "closed", "revoked", "withdrawn", "expired", "cancelled")
# The holder has no permit to pay for, so the city does not ask for what was still unpaid. Staff can still record money.
UNCOLLECTED_PERMIT_STATUSES = ("denied", "revoked", "withdrawn", "cancelled")
# Nothing can be paid online on these. A draft is not sent in.
UNPAYABLE_PERMIT_STATUSES = ("draft", *UNCOLLECTED_PERMIT_STATUSES)
# A card payment that arrives late is not credited to these. On one denied or withdrawn since checkout began, it is.
UNCREDITED_PERMIT_STATUSES = ("draft", "revoked", "cancelled")
# A permit that another one waits for has been granted: work may go on, or is done.
GRANTED_PERMIT_STATUSES = ("approved", "issued", "closed")
# Nor does one with these wait for a decision.
DECIDED_PERMIT_STATUSES = ("approved", "issued", *FINISHED_PERMIT_STATUSES)
PERMIT_KINDS = get_args(PermitKind)
# Staff may revoke a permit that is in force. A closed one is finished work, and an expired one authorizes nothing.
REVOCABLE_PERMIT_STATUSES = ("approved", "issued")
REVOCATION_REASON_LIMIT = 2000
# A license or permit can be renewed from the day it is approved, and after it has run out.
RENEWABLE_PERMIT_STATUSES = ("approved", "issued", "closed", "expired")
# A renewal with one of these never took effect.
FAILED_RENEWAL_STATUSES = ("denied", "withdrawn", "cancelled")
WORKFLOW_STATUSES = ("pending", "in_progress", "approved", "revisions_required", "na")
# What the upload screens offer. A document uploaded before this list was checked can have any other text.
PERMIT_DOC_CATEGORIES = (
    "Certificate of Insurance", "Design Plans", "Land Survey / Photos", "As-Built", "Inspection Report", "Inspection Photo", "Other",
)
INSPECTION_RESULTS = ("scheduled", "passed", "failed", "partial", "cancelled")

DEFAULT_WORKFLOW_TEMPLATE = [
    {"step_name": "Staff Review & Approval", "department": "Permits", "assigned_to": ""},
]

TABLES = """
CREATE TABLE permit_portal_settings (
    id                      INTEGER PRIMARY KEY CHECK (id = 1),
    general_instructions    TEXT NOT NULL DEFAULT '',
    required_documents_note TEXT NOT NULL DEFAULT '',
    fee_schedule_url        TEXT NOT NULL DEFAULT '',
    fee_schedule_label      TEXT NOT NULL DEFAULT '',
    payment_instructions    TEXT NOT NULL DEFAULT '',
    payment_url             TEXT NOT NULL DEFAULT '',
    ledger_config           JSONB NOT NULL DEFAULT '{}'::jsonb,
    valuation_brackets      JSONB NOT NULL DEFAULT '[]'::jsonb,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE permit_types (
    id                         BIGSERIAL PRIMARY KEY,
    name                       TEXT NOT NULL UNIQUE,
    description                TEXT NOT NULL DEFAULT '',
    sort_order                 INTEGER NOT NULL DEFAULT 0,
    is_active                  BOOLEAN NOT NULL DEFAULT TRUE,
    kind                       TEXT NOT NULL DEFAULT 'construction'
        CONSTRAINT permit_types_kind_allowed CHECK (kind IN ('construction', 'annual_license')),
    expiration_rule            TEXT NOT NULL DEFAULT 'none'
        CONSTRAINT permit_types_expiration_rule_allowed CHECK (expiration_rule IN (
            'none', 'calendar_year', 'one_year'
        )),
    required_fields            JSONB NOT NULL DEFAULT '["property_address"]'::jsonb,
    custom_fields              JSONB NOT NULL DEFAULT '[]'::jsonb,
    workflow_template          JSONB NOT NULL DEFAULT '[]'::jsonb,
    pricing_mode               TEXT NOT NULL DEFAULT 'quote_required'
        CONSTRAINT permit_types_pricing_mode_allowed CHECK (pricing_mode IN (
            'fixed_instant', 'base_plus_review', 'quote_required', 'valuation'
        )),
    base_fee_cents             INTEGER,
    state_surcharge_cents      INTEGER NOT NULL DEFAULT 0,
    auto_issue_on_payment      BOOLEAN NOT NULL DEFAULT FALSE,
    requires_as_built          BOOLEAN NOT NULL DEFAULT FALSE,
    as_built_requirements_text TEXT NOT NULL DEFAULT '',
    as_built_approver_role     TEXT NOT NULL DEFAULT 'city_engineer'
        CONSTRAINT permit_types_as_built_approver_role_allowed CHECK (as_built_approver_role IN (
            'building_inspector', 'city_engineer', 'zoning_admin', 'clerk'
        )),
    decision_days              INTEGER
        CONSTRAINT permit_types_decision_days_allowed CHECK (decision_days BETWEEN 1 AND 730),
    decision_days_extended     INTEGER
        CONSTRAINT permit_types_decision_days_extended_allowed CHECK (
            decision_days_extended IS NULL
            OR (decision_days IS NOT NULL AND decision_days_extended > decision_days AND decision_days_extended <= 730)
        )
);
CREATE UNIQUE INDEX permit_types_name_any_case_uniq ON permit_types (LOWER(name)) WHERE name <> '';

CREATE TABLE permit_uses (
    id                BIGSERIAL PRIMARY KEY,
    permit_type_id    BIGINT NOT NULL REFERENCES permit_types(id) ON DELETE CASCADE,
    name              TEXT NOT NULL,
    description       TEXT NOT NULL DEFAULT '',
    -- Empty when the city works it out.
    fee_amount_cents  BIGINT
        CONSTRAINT permit_uses_fee_amount_cents_check CHECK (fee_amount_cents >= 0),
    fee_is_yearly     BOOLEAN NOT NULL DEFAULT FALSE,
    fee_formula       TEXT NOT NULL DEFAULT '',
    fee_note          TEXT NOT NULL DEFAULT '',
    requires_plans    BOOLEAN NOT NULL DEFAULT FALSE,
    requires_coi      BOOLEAN NOT NULL DEFAULT FALSE,
    requires_survey   BOOLEAN NOT NULL DEFAULT FALSE,
    extra_documents   JSONB NOT NULL DEFAULT '[]'::jsonb,
    gives_occupancy   BOOLEAN NOT NULL DEFAULT FALSE,
    sort_order        INTEGER NOT NULL DEFAULT 0,
    is_active         BOOLEAN NOT NULL DEFAULT TRUE,
    gl_account_code   TEXT NOT NULL DEFAULT '',
    upfront_fee_cents INTEGER
        CONSTRAINT permit_uses_upfront_fee_cents_not_negative CHECK (upfront_fee_cents >= 0),
    escrow_cents      INTEGER NOT NULL DEFAULT 0
        CONSTRAINT permit_uses_escrow_cents_not_negative CHECK (escrow_cents >= 0),
    UNIQUE (permit_type_id, name)
);
CREATE INDEX permit_uses_type_idx ON permit_uses (permit_type_id, sort_order, id);
CREATE UNIQUE INDEX permit_uses_name_any_case_uniq ON permit_uses (permit_type_id, LOWER(name)) WHERE name <> '';

CREATE TABLE permit_parcels (
    id              BIGSERIAL PRIMARY KEY,
    parcel_id       TEXT NOT NULL UNIQUE,
    address         TEXT NOT NULL DEFAULT '',
    building_name   TEXT NOT NULL DEFAULT '',
    suite_name      TEXT NOT NULL DEFAULT '',
    owner_name      TEXT NOT NULL DEFAULT '',
    lot             TEXT NOT NULL DEFAULT '',
    block           TEXT NOT NULL DEFAULT '',
    section         TEXT NOT NULL DEFAULT '',
    notes           TEXT NOT NULL DEFAULT '',
    latitude        DOUBLE PRECISION,
    longitude       DOUBLE PRECISION,
    zoning_district TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX permit_parcels_parcel_id_any_case_uniq ON permit_parcels (LOWER(parcel_id)) WHERE parcel_id <> '';

CREATE TABLE contractor_licenses (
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
    bond_amount_cents    BIGINT
        CONSTRAINT contractor_licenses_bond_amount_cents_check CHECK (bond_amount_cents >= 0),
    bond_expires_at      DATE,
    status               TEXT NOT NULL DEFAULT 'active'
        CONSTRAINT contractor_licenses_status_allowed CHECK (status IN (
            'active', 'pending', 'suspended', 'expired', 'revoked'
        )),
    notes                TEXT NOT NULL DEFAULT '',
    coi_filename         TEXT NOT NULL DEFAULT '',
    coi_content_type     TEXT NOT NULL DEFAULT '',
    coi_size_bytes       BIGINT NOT NULL DEFAULT 0,
    coi_object_key       TEXT NOT NULL DEFAULT '',
    user_id              BIGINT REFERENCES users(id) ON DELETE SET NULL,
    license_checked      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX contractor_licenses_user_idx ON contractor_licenses (user_id);
CREATE INDEX contractor_licenses_status_idx ON contractor_licenses (status, business_name);
CREATE UNIQUE INDEX contractor_licenses_license_number_any_case_uniq ON contractor_licenses (LOWER(license_number)) WHERE license_number <> '';

CREATE TABLE permits (
    id                     BIGSERIAL PRIMARY KEY,
    permit_number          TEXT NOT NULL UNIQUE,
    applicant_user_id      BIGINT REFERENCES users(id) ON DELETE SET NULL,
    applicant_username     TEXT NOT NULL DEFAULT '',
    permit_type_id         BIGINT REFERENCES permit_types(id) ON DELETE SET NULL,
    permit_use_id          BIGINT REFERENCES permit_uses(id) ON DELETE SET NULL,
    permit_type_name       TEXT NOT NULL DEFAULT '',
    permit_use_name        TEXT NOT NULL DEFAULT '',
    applicant_name         TEXT NOT NULL DEFAULT '',
    applicant_email        TEXT NOT NULL DEFAULT '',
    applicant_phone        TEXT NOT NULL DEFAULT '',
    property_address       TEXT NOT NULL DEFAULT '',
    building_name          TEXT NOT NULL DEFAULT '',
    suite_name             TEXT NOT NULL DEFAULT '',
    parcel_id              TEXT NOT NULL DEFAULT '',
    owner_name             TEXT NOT NULL DEFAULT '',
    contractor_id          BIGINT REFERENCES contractor_licenses(id) ON DELETE SET NULL DEFERRABLE INITIALLY IMMEDIATE,
    contractor_name        TEXT NOT NULL DEFAULT '',
    contractor_license     TEXT NOT NULL DEFAULT '',
    project_description    TEXT NOT NULL DEFAULT '',
    estimated_value_cents  BIGINT
        CONSTRAINT permits_estimated_value_cents_check CHECK (estimated_value_cents >= 0),
    accepted_terms         BOOLEAN NOT NULL DEFAULT FALSE,
    status                 TEXT NOT NULL DEFAULT 'submitted'
        CONSTRAINT permits_status_allowed CHECK (status IN (
            'draft', 'submitted', 'under_review', 'needs_info', 'approved', 'issued', 'denied', 'closed', 'revoked',
            'withdrawn', 'expired', 'cancelled'
        )),
    fee_amount_cents       BIGINT
        CONSTRAINT permits_fee_amount_cents_check CHECK (fee_amount_cents >= 0),
    payment_status         TEXT NOT NULL DEFAULT 'unpaid'
        CONSTRAINT permits_payment_status_allowed CHECK (payment_status IN ('unpaid', 'paid', 'waived', 'refunded')),
    review_notes           TEXT NOT NULL DEFAULT '',
    reviewed_by            TEXT NOT NULL DEFAULT '',
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    issued_at              TIMESTAMPTZ,
    expires_at             DATE,
    permit_kind            TEXT NOT NULL DEFAULT 'construction'
        CONSTRAINT permits_permit_kind_allowed CHECK (permit_kind IN ('construction', 'annual_license')),
    renewed_from_id        BIGINT REFERENCES permits(id) ON DELETE SET NULL,
    project_name           TEXT NOT NULL DEFAULT '',
    custom_data            JSONB NOT NULL DEFAULT '{}'::jsonb,
    planning_data          JSONB NOT NULL DEFAULT '{}'::jsonb,
    as_built_status        TEXT NOT NULL DEFAULT 'not_required'
        CONSTRAINT permits_as_built_status_allowed CHECK (as_built_status IN (
            'not_required', 'pending_submission', 'under_review', 'approved', 'revision_requested'
        )),
    as_built_approved_by   TEXT NOT NULL DEFAULT '',
    as_built_approved_at   TIMESTAMPTZ,
    parcel_verified_by     TEXT NOT NULL DEFAULT '',
    applicant_email_set_by TEXT NOT NULL DEFAULT '',
    escrow_required_cents  INTEGER NOT NULL DEFAULT 0,
    assessment_final_date  DATE,
    assigned_to                 TEXT NOT NULL DEFAULT '',
    closed_at                   TIMESTAMPTZ,
    certificate_override_reason TEXT NOT NULL DEFAULT '',
    certificate_override_by     TEXT NOT NULL DEFAULT '',
    certificate_override_at     TIMESTAMPTZ,
    verify_code                 TEXT NOT NULL DEFAULT replace(gen_random_uuid()::text, '-', ''),
    revocation_reason           TEXT NOT NULL DEFAULT '',
    revoked_from_status         TEXT NOT NULL DEFAULT ''
        CONSTRAINT permits_revoked_from_status_allowed CHECK (revoked_from_status IN (
            '', 'draft', 'submitted', 'under_review', 'needs_info', 'approved', 'issued', 'denied',
            'closed', 'withdrawn', 'revoked', 'expired', 'cancelled'
        )),
    property_id                 BIGINT REFERENCES permit_parcels(id) ON DELETE SET NULL DEFERRABLE
);
CREATE INDEX permits_user_idx ON permits (applicant_user_id, created_at DESC);
CREATE INDEX permits_status_idx ON permits (status, created_at DESC);
CREATE INDEX permits_contractor_idx ON permits (contractor_id);
CREATE INDEX permits_renewed_from_idx ON permits (renewed_from_id) WHERE renewed_from_id IS NOT NULL;
CREATE INDEX permits_permit_type_idx ON permits (permit_type_id) WHERE permit_type_id IS NOT NULL;
CREATE INDEX permits_permit_use_idx ON permits (permit_use_id) WHERE permit_use_id IS NOT NULL;
CREATE INDEX permits_property_idx ON permits (property_id);
-- Numbers are looked up ignoring case.
CREATE INDEX permits_number_upper_idx ON permits (UPPER(permit_number));
CREATE UNIQUE INDEX permits_verify_code_uniq ON permits (verify_code);

CREATE TABLE permit_watchers (
    permit_id  BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    added_by   TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (permit_id, user_id)
);
CREATE INDEX permit_watchers_user_idx ON permit_watchers (user_id);

CREATE TABLE permit_activity_log (
    id             BIGSERIAL PRIMARY KEY,
    permit_id      BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    action         TEXT NOT NULL,
    actor_username TEXT NOT NULL DEFAULT '',
    note           TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX permit_activity_permit_idx ON permit_activity_log (permit_id, id);

CREATE TABLE permit_links (
    id               BIGSERIAL PRIMARY KEY,
    source_permit_id BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    target_permit_id BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    link_type        TEXT NOT NULL DEFAULT 'related'
        CONSTRAINT permit_links_link_type_allowed CHECK (link_type IN ('related', 'enables')),
    notes            TEXT NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_permit_id, target_permit_id, link_type)
);
CREATE INDEX permit_links_target_idx ON permit_links (target_permit_id);

CREATE TABLE property_surveys (
    id            BIGSERIAL PRIMARY KEY,
    property_id   BIGINT NOT NULL REFERENCES permit_parcels(id) ON DELETE CASCADE,
    permit_id     BIGINT REFERENCES permits(id) ON DELETE SET NULL,
    survey_type   TEXT NOT NULL DEFAULT 'other'
        CONSTRAINT property_surveys_survey_type_allowed CHECK (survey_type IN (
            'boundary', 'topographic', 'as_built', 'wetland_shoreland', 'other'
        )),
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
CREATE INDEX property_surveys_prop_idx ON property_surveys (property_id, id DESC);
CREATE INDEX property_surveys_permit_idx ON property_surveys (permit_id) WHERE permit_id IS NOT NULL;

CREATE TABLE permit_workflow_steps (
    id           BIGSERIAL PRIMARY KEY,
    permit_id    BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    step_name    TEXT NOT NULL,
    department   TEXT NOT NULL DEFAULT '',
    assigned_to  TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'pending'
        CONSTRAINT permit_workflow_steps_status_allowed CHECK (status IN (
            'pending', 'in_progress', 'approved', 'revisions_required', 'na'
        )),
    notes        TEXT NOT NULL DEFAULT '',
    completed_at TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX permit_workflow_permit_idx ON permit_workflow_steps (permit_id, id);

CREATE TABLE permit_inspections (
    id               BIGSERIAL PRIMARY KEY,
    permit_id        BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    inspection_type  TEXT NOT NULL,
    scheduled_date   DATE,
    requested_window TEXT NOT NULL DEFAULT '',
    inspector        TEXT NOT NULL DEFAULT '',
    result           TEXT NOT NULL DEFAULT 'scheduled'
        CONSTRAINT permit_inspections_result_allowed CHECK (result IN (
            'scheduled', 'passed', 'failed', 'partial', 'cancelled'
        )),
    notes            TEXT NOT NULL DEFAULT '',
    checklist        JSONB NOT NULL DEFAULT '[]'::jsonb,
    signature_data   TEXT NOT NULL DEFAULT '',
    signed_by             TEXT NOT NULL DEFAULT '',
    completed_at          TIMESTAMPTZ,
    awaiting_confirmation BOOLEAN NOT NULL DEFAULT FALSE,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX permit_inspections_permit_idx ON permit_inspections (permit_id, id);

CREATE TABLE permit_documents (
    id             BIGSERIAL PRIMARY KEY,
    permit_id      BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    doc_category   TEXT NOT NULL DEFAULT 'Other',
    title          TEXT NOT NULL DEFAULT '',
    filename       TEXT NOT NULL,
    content_type   TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes     BIGINT NOT NULL DEFAULT 0,
    sha256         TEXT NOT NULL DEFAULT '',
    object_key     TEXT NOT NULL,
    uploaded_by    TEXT NOT NULL DEFAULT '',
    inspection_id  BIGINT REFERENCES permit_inspections(id) ON DELETE SET NULL,
    revision_round INTEGER NOT NULL DEFAULT 1,
    is_superseded  BOOLEAN NOT NULL DEFAULT FALSE,
    checklist_item TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX permit_documents_permit_idx ON permit_documents (permit_id, id);
CREATE INDEX permit_documents_inspection_idx ON permit_documents (inspection_id) WHERE inspection_id IS NOT NULL;

CREATE TABLE permit_messages (
    id              BIGSERIAL PRIMARY KEY,
    permit_id       BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    sender_username TEXT NOT NULL DEFAULT '',
    sender_role     TEXT NOT NULL DEFAULT '',
    is_internal     BOOLEAN NOT NULL DEFAULT FALSE,
    body            TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX permit_messages_permit_idx ON permit_messages (permit_id, id);

CREATE TABLE contractor_documents (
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
    checklist_item TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX contractor_documents_cid_idx ON contractor_documents (contractor_id, id);

CREATE TABLE permit_fee_entries (
    id               BIGSERIAL PRIMARY KEY,
    permit_id        BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    entry_type       TEXT NOT NULL DEFAULT 'fee',
    description      TEXT NOT NULL,
    amount_cents     INTEGER NOT NULL DEFAULT 0,
    payment_method   TEXT NOT NULL DEFAULT '',
    reference_number TEXT NOT NULL DEFAULT '',
    recorded_by      TEXT NOT NULL DEFAULT '',
    notes            TEXT NOT NULL DEFAULT '',
    category         TEXT NOT NULL DEFAULT 'other'
        CONSTRAINT permit_fee_entries_category_allowed CHECK (category IN (
            'base_permit', 'state_surcharge', 'admin', 'planner', 'engineer', 'consultant', 'other'
        )),
    status           TEXT NOT NULL DEFAULT 'unpaid'
        CONSTRAINT permit_fee_entries_status_allowed CHECK (status IN ('unpaid', 'paid', 'waived')),
    invoice_ref      TEXT NOT NULL DEFAULT '',
    paid_fee_id      BIGINT REFERENCES permit_fee_entries(id) ON DELETE SET NULL DEFERRABLE,
    paid_at          TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT permit_fee_entries_entry_type_allowed CHECK (entry_type IN (
        'fee', 'payment', 'refund', 'waiver', 'escrow_deposit', 'escrow_refund', 'adjustment'
    )),
    CONSTRAINT permit_fee_entries_amount_cents_not_negative CHECK (entry_type = 'adjustment' OR amount_cents >= 0)
);
CREATE INDEX permit_fee_entries_permit_idx ON permit_fee_entries (permit_id, id);
CREATE INDEX permit_fee_entries_paid_fee_idx ON permit_fee_entries (paid_fee_id);

CREATE TABLE recurring_compliance_programs (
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
    last_result          TEXT NOT NULL DEFAULT 'pending'
        CONSTRAINT recurring_compliance_programs_last_result_allowed CHECK (last_result IN (
            'pending', 'passed', 'failed', 'conditional'
        )),
    inspector            TEXT NOT NULL DEFAULT '',
    certificate_number   TEXT NOT NULL DEFAULT '',
    status               TEXT NOT NULL DEFAULT 'active'
        CONSTRAINT recurring_compliance_programs_status_allowed CHECK (status IN (
            'active', 'non_compliant', 'suspended', 'inactive'
        )),
    notes                       TEXT NOT NULL DEFAULT '',
    certificate_override_reason TEXT NOT NULL DEFAULT '',
    certificate_override_by     TEXT NOT NULL DEFAULT '',
    certificate_override_at     TIMESTAMPTZ,
    verify_code                 TEXT NOT NULL DEFAULT replace(gen_random_uuid()::text, '-', ''),
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX recurring_comp_next_idx ON recurring_compliance_programs (status, next_inspection_date);
CREATE UNIQUE INDEX recurring_compliance_programs_verify_code_uniq ON recurring_compliance_programs (verify_code);

CREATE TABLE permit_ai_reviews (
    id         BIGSERIAL PRIMARY KEY,
    permit_id  BIGINT NOT NULL REFERENCES permits(id) ON DELETE CASCADE,
    check_type TEXT NOT NULL
        CONSTRAINT permit_ai_reviews_check_type_allowed CHECK (check_type IN ('completeness', 'code_check')),
    model      TEXT NOT NULL DEFAULT '',
    report     TEXT NOT NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX permit_ai_reviews_permit_idx ON permit_ai_reviews (permit_id, id DESC);
"""

DEFAULT_VALUATION_BRACKETS: list[dict[str, Any]] = [
    {"max_valuation": 2000.0, "base_fee": 75.0, "excess_over": 0.0, "rate_per_unit": 0.0, "unit_size": 1000.0, "round_up_fraction": False},
    {"max_valuation": 25000.0, "base_fee": 75.0, "excess_over": 2000.0, "rate_per_unit": 12.0, "unit_size": 1000.0, "round_up_fraction": False},
    {"max_valuation": 100000.0, "base_fee": 351.0, "excess_over": 25000.0, "rate_per_unit": 9.0, "unit_size": 1000.0, "round_up_fraction": False},
    {"max_valuation": None, "base_fee": 1026.0, "excess_over": 100000.0, "rate_per_unit": 6.0, "unit_size": 1000.0, "round_up_fraction": False},
]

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
    "fee_schedule_url": env_settings.default_fee_schedule_url,
    "fee_schedule_label": env_settings.default_fee_schedule_label,
    "payment_instructions": (
        "Payment may be made online via the City website payment portal or at City Hall once "
        "your application is reviewed and fees are assessed."
    ),
    "payment_url": "",
    "valuation_brackets": list(DEFAULT_VALUATION_BRACKETS),
}

def add_defaults(conn: Conn) -> None:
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
