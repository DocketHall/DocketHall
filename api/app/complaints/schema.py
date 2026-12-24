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

"""Administrative Complaints module (City Code Section 618): intake, private complainant
data protection (MN Stat. 13.44), public complaint log book, investigation reports,
Notice of Violation (<=60-day deadline), Council referral, and final resolution.
"""
import math
import re


from ..civic_time import city_today
from ..db import pool
from ..auth.config import is_demo_mode
from ..locks import AdvisoryLock
from .. import migrations
from ..rows import Conn, returned_row


MAX_COMPLAINT_DOC_BYTES = 25 * 1024 * 1024
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
VALID_CHANNELS = {"written", "oral", "anonymous"}
VALID_STATUSES = {
    "submitted",
    "investigating",
    "informal_resolution",
    "notice_of_violation",
    "hearing_requested",
    "council_review",
    "resolved",
    "dismissed",
}
VALID_DOC_CATEGORIES = {
    "evidence",
    "investigation_report",
    "notice_of_violation",
    "correspondence",
    "other",
}
VALID_ENFORCEMENT_STAGES = {
    "intake",
    "courtesy_warning",
    "formal_nov",
    "reinspection",
    "citation",
    "abatement",
    "closed",
}
VALID_REINSPECTION_OUTCOMES = {"scheduled", "in_compliance", "non_compliant", "extended"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS complaints (
    id                          BIGSERIAL PRIMARY KEY,
    complaint_number            TEXT NOT NULL UNIQUE,
    intake_channel              TEXT NOT NULL DEFAULT 'written',
    is_anonymous                BOOLEAN NOT NULL DEFAULT FALSE,
    is_real_property_complaint  BOOLEAN NOT NULL DEFAULT TRUE,

    -- Confidential complainant fields (never exposed in public log book)
    complainant_user_id         BIGINT,
    complainant_username        TEXT NOT NULL DEFAULT '',
    complainant_name            TEXT NOT NULL DEFAULT '',
    complainant_email           TEXT NOT NULL DEFAULT '',
    complainant_phone           TEXT NOT NULL DEFAULT '',
    complainant_address         TEXT NOT NULL DEFAULT '',

    -- Public subject & conduct fields
    subject_property_address    TEXT NOT NULL DEFAULT '',
    subject_person_name         TEXT NOT NULL DEFAULT '',
    ordinance_section           TEXT NOT NULL DEFAULT '',
    conduct_description         TEXT NOT NULL DEFAULT '',
    date_observed               TEXT NOT NULL DEFAULT '',

    -- Workflow & investigation (Section 618.030 - 618.070)
    status                      TEXT NOT NULL DEFAULT 'submitted',
    assigned_to                 TEXT NOT NULL DEFAULT '',
    assisting_agency            TEXT NOT NULL DEFAULT '',
    investigation_report        TEXT NOT NULL DEFAULT '',
    internal_notes              TEXT NOT NULL DEFAULT '',

    -- Notice of Violation (Section 618.040)
    nov_issued_at               TIMESTAMPTZ,
    nov_issuing_official        TEXT NOT NULL DEFAULT '',
    nov_violation_datetime      TEXT NOT NULL DEFAULT '',
    nov_required_action         TEXT NOT NULL DEFAULT '',
    nov_compliance_deadline     TEXT NOT NULL DEFAULT '',
    hearing_requested_at        TIMESTAMPTZ,
    council_meeting_date        TEXT NOT NULL DEFAULT '',

    -- Final resolution (Section 618.070)
    final_resolution            TEXT NOT NULL DEFAULT '',
    resolved_at                 TIMESTAMPTZ,

    -- Deeper Code Enforcement Lifecycle
    code_section_id             BIGINT,
    enforcement_stage           TEXT NOT NULL DEFAULT 'intake',
    reinspection_date           TEXT NOT NULL DEFAULT '',
    citation_amount             TEXT NOT NULL DEFAULT '',
    citation_issued_at          TIMESTAMPTZ,

    created_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    latitude                    DOUBLE PRECISION,
    longitude                   DOUBLE PRECISION,
    upload_token_hash           TEXT NOT NULL DEFAULT ''
);
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS code_section_id BIGINT;
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS enforcement_stage TEXT NOT NULL DEFAULT 'intake';
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS reinspection_date TEXT NOT NULL DEFAULT '';
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS citation_amount TEXT NOT NULL DEFAULT '';
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS citation_issued_at TIMESTAMPTZ;
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION;
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS upload_token_hash TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS complaints_status_idx ON complaints(status);
CREATE INDEX IF NOT EXISTS complaints_user_idx ON complaints(complainant_user_id);

CREATE TABLE IF NOT EXISTS complaint_reinspections (
    id             BIGSERIAL PRIMARY KEY,
    complaint_id   BIGINT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    inspect_date   TEXT NOT NULL DEFAULT '',
    inspector      TEXT NOT NULL DEFAULT '',
    outcome        TEXT NOT NULL DEFAULT 'scheduled',
    notes          TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS complaint_reinspections_cid_idx ON complaint_reinspections(complaint_id, id);

CREATE TABLE IF NOT EXISTS complaint_documents (
    id              BIGSERIAL PRIMARY KEY,
    complaint_id    BIGINT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    doc_category    TEXT NOT NULL DEFAULT 'evidence',
    is_confidential BOOLEAN NOT NULL DEFAULT FALSE,
    pending_review  BOOLEAN NOT NULL DEFAULT FALSE,
    title           TEXT NOT NULL DEFAULT '',
    filename        TEXT NOT NULL,
    content_type    TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes      BIGINT NOT NULL DEFAULT 0,
    sha256          TEXT NOT NULL DEFAULT '',
    object_key      TEXT NOT NULL,
    uploaded_by     TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE complaint_documents ADD COLUMN IF NOT EXISTS pending_review BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS complaint_documents_cid_idx ON complaint_documents(complaint_id);

CREATE TABLE IF NOT EXISTS complaint_activity_log (
    id              BIGSERIAL PRIMARY KEY,
    complaint_id    BIGINT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    action          TEXT NOT NULL,
    actor_username  TEXT NOT NULL DEFAULT '',
    is_internal     BOOLEAN NOT NULL DEFAULT FALSE,
    note            TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS complaint_activity_cid_idx ON complaint_activity_log(complaint_id);
CREATE TABLE IF NOT EXISTS complaint_messages (
    id              BIGSERIAL PRIMARY KEY,
    complaint_id    BIGINT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    sender_username TEXT NOT NULL DEFAULT '',
    sender_role     TEXT NOT NULL DEFAULT '',
    is_internal     BOOLEAN NOT NULL DEFAULT FALSE,
    body            TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS complaint_messages_cid_idx ON complaint_messages(complaint_id, id);
CREATE TABLE IF NOT EXISTS complaint_settings (
    id                  INTEGER PRIMARY KEY CHECK (id = 1),
    code_citation       TEXT NOT NULL DEFAULT '',
    privacy_statute     TEXT NOT NULL DEFAULT '',
    max_compliance_days INTEGER NOT NULL DEFAULT 60,
    ordinance_presets   JSONB NOT NULL DEFAULT '["Zoning / Land Use","Property Maintenance / Nuisance","Noise / Animal Control","Sign / Right-of-Way","Other / Unknown"]'::jsonb,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public_works_orders (
    id                  BIGSERIAL PRIMARY KEY,
    work_order_number   TEXT NOT NULL UNIQUE,
    source_complaint_id BIGINT,
    category            TEXT NOT NULL DEFAULT 'Pothole / Street',
    asset_id            TEXT NOT NULL DEFAULT '',
    location            TEXT NOT NULL DEFAULT '',
    description         TEXT NOT NULL,
    priority            TEXT NOT NULL DEFAULT 'normal',
    status              TEXT NOT NULL DEFAULT 'open',
    assigned_crew       TEXT NOT NULL DEFAULT '',
    estimated_cost      TEXT NOT NULL DEFAULT '',
    reporter_name       TEXT NOT NULL DEFAULT '',
    reporter_email      TEXT NOT NULL DEFAULT '',
    completion_notes    TEXT NOT NULL DEFAULT '',
    completed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    latitude            DOUBLE PRECISION,
    longitude           DOUBLE PRECISION
);
ALTER TABLE public_works_orders ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION;
ALTER TABLE public_works_orders ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;
CREATE TABLE IF NOT EXISTS municipal_assets (
    id                          BIGSERIAL PRIMARY KEY,
    asset_tag                   TEXT NOT NULL UNIQUE,
    name                        TEXT NOT NULL,
    category                    TEXT NOT NULL DEFAULT 'Streets & Sidewalks',
    location                    TEXT NOT NULL DEFAULT '',
    status                      TEXT NOT NULL DEFAULT 'operational',
    condition                   TEXT NOT NULL DEFAULT 'good',
    manufacturer                TEXT NOT NULL DEFAULT '',
    model_serial                TEXT NOT NULL DEFAULT '',
    installed_date              DATE,
    warranty_expires            DATE,
    maintenance_interval_days   INTEGER NOT NULL DEFAULT 0,
    last_maintained_at          DATE,
    next_maintenance_due        DATE,
    notes                       TEXT NOT NULL DEFAULT '',
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE public_works_orders ADD COLUMN IF NOT EXISTS asset_record_id BIGINT REFERENCES municipal_assets(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS pwo_status_idx ON public_works_orders(status, id DESC);
CREATE INDEX IF NOT EXISTS idx_pwo_asset_record ON public_works_orders(asset_record_id);
"""

TABLES = """
CREATE TABLE complaints (
    id                         BIGSERIAL PRIMARY KEY,
    complaint_number           TEXT NOT NULL UNIQUE,
    intake_channel             TEXT NOT NULL DEFAULT 'written'
        CONSTRAINT complaints_intake_channel_allowed CHECK (intake_channel IN ('written', 'oral', 'anonymous')),
    is_anonymous               BOOLEAN NOT NULL DEFAULT FALSE,
    is_real_property_complaint BOOLEAN NOT NULL DEFAULT TRUE,
    -- Confidential complainant fields (never exposed in public log book)
    complainant_user_id        BIGINT REFERENCES users(id) ON DELETE SET NULL,
    complainant_username       TEXT NOT NULL DEFAULT '',
    complainant_name           TEXT NOT NULL DEFAULT '',
    complainant_email          TEXT NOT NULL DEFAULT '',
    complainant_phone          TEXT NOT NULL DEFAULT '',
    complainant_address        TEXT NOT NULL DEFAULT '',
    -- Public subject & conduct fields
    subject_property_address   TEXT NOT NULL DEFAULT '',
    subject_person_name        TEXT NOT NULL DEFAULT '',
    ordinance_section          TEXT NOT NULL DEFAULT '',
    conduct_description        TEXT NOT NULL DEFAULT '',
    date_observed              TEXT NOT NULL DEFAULT '',
    -- Workflow & investigation (Section 618.030 - 618.070)
    status                     TEXT NOT NULL DEFAULT 'submitted'
        CONSTRAINT complaints_status_allowed CHECK (status IN (
            'submitted', 'investigating', 'informal_resolution', 'notice_of_violation', 'hearing_requested',
            'council_review', 'resolved', 'dismissed'
        )),
    assigned_to                TEXT NOT NULL DEFAULT '',
    assisting_agency           TEXT NOT NULL DEFAULT '',
    investigation_report       TEXT NOT NULL DEFAULT '',
    internal_notes             TEXT NOT NULL DEFAULT '',
    -- Notice of Violation (Section 618.040)
    nov_issued_at              TIMESTAMPTZ,
    nov_issuing_official       TEXT NOT NULL DEFAULT '',
    nov_violation_datetime     TEXT NOT NULL DEFAULT '',
    nov_required_action        TEXT NOT NULL DEFAULT '',
    nov_compliance_deadline    TEXT NOT NULL DEFAULT '',
    hearing_requested_at       TIMESTAMPTZ,
    council_meeting_date       TEXT NOT NULL DEFAULT '',
    -- Final resolution (Section 618.070)
    final_resolution           TEXT NOT NULL DEFAULT '',
    resolved_at                TIMESTAMPTZ,
    -- Deeper Code Enforcement Lifecycle
    code_section_id            BIGINT,
    enforcement_stage          TEXT NOT NULL DEFAULT 'intake'
        CONSTRAINT complaints_enforcement_stage_allowed CHECK (enforcement_stage IN (
            'intake', 'courtesy_warning', 'formal_nov', 'reinspection', 'citation', 'abatement', 'closed'
        )),
    reinspection_date          TEXT NOT NULL DEFAULT '',
    citation_amount_cents      BIGINT
        CONSTRAINT complaints_citation_amount_cents_not_negative CHECK (citation_amount_cents >= 0),
    citation_issued_at         TIMESTAMPTZ,
    created_at                 TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                 TIMESTAMPTZ NOT NULL DEFAULT now(),
    latitude                   DOUBLE PRECISION,
    longitude                  DOUBLE PRECISION,
    upload_token_hash          TEXT NOT NULL DEFAULT ''
);
CREATE INDEX complaints_status_idx ON complaints (status);
CREATE INDEX complaints_user_idx ON complaints (complainant_user_id);
-- Numbers are looked up ignoring case.
CREATE INDEX complaints_number_upper_idx ON complaints (UPPER(complaint_number));

CREATE TABLE complaint_reinspections (
    id           BIGSERIAL PRIMARY KEY,
    complaint_id BIGINT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    inspect_date TEXT NOT NULL DEFAULT '',
    inspector    TEXT NOT NULL DEFAULT '',
    outcome      TEXT NOT NULL DEFAULT 'scheduled'
        CONSTRAINT complaint_reinspections_outcome_allowed CHECK (outcome IN (
            'scheduled', 'in_compliance', 'non_compliant', 'extended'
        )),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX complaint_reinspections_cid_idx ON complaint_reinspections (complaint_id, id);

CREATE TABLE complaint_documents (
    id              BIGSERIAL PRIMARY KEY,
    complaint_id    BIGINT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    doc_category    TEXT NOT NULL DEFAULT 'evidence'
        CONSTRAINT complaint_documents_doc_category_allowed CHECK (doc_category IN (
            'evidence', 'investigation_report', 'notice_of_violation', 'correspondence', 'other'
        )),
    is_confidential BOOLEAN NOT NULL DEFAULT FALSE,
    pending_review  BOOLEAN NOT NULL DEFAULT FALSE,
    title           TEXT NOT NULL DEFAULT '',
    filename        TEXT NOT NULL,
    content_type    TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes      BIGINT NOT NULL DEFAULT 0,
    sha256          TEXT NOT NULL DEFAULT '',
    object_key      TEXT NOT NULL,
    uploaded_by     TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX complaint_documents_cid_idx ON complaint_documents (complaint_id);

CREATE TABLE complaint_activity_log (
    id             BIGSERIAL PRIMARY KEY,
    complaint_id   BIGINT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    action         TEXT NOT NULL,
    actor_username TEXT NOT NULL DEFAULT '',
    is_internal    BOOLEAN NOT NULL DEFAULT FALSE,
    note           TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX complaint_activity_cid_idx ON complaint_activity_log (complaint_id);

CREATE TABLE complaint_messages (
    id              BIGSERIAL PRIMARY KEY,
    complaint_id    BIGINT NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    sender_username TEXT NOT NULL DEFAULT '',
    sender_role     TEXT NOT NULL DEFAULT '',
    is_internal     BOOLEAN NOT NULL DEFAULT FALSE,
    body            TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX complaint_messages_cid_idx ON complaint_messages (complaint_id, id);

CREATE TABLE complaint_settings (
    id                  INTEGER PRIMARY KEY CHECK (id = 1),
    code_citation       TEXT NOT NULL DEFAULT '',
    privacy_statute     TEXT NOT NULL DEFAULT '',
    max_compliance_days INTEGER NOT NULL DEFAULT 60,
    ordinance_presets   JSONB NOT NULL DEFAULT '["Zoning / Land Use","Property Maintenance / Nuisance","Noise / Animal Control","Sign / Right-of-Way","Other / Unknown"]'::jsonb,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE municipal_assets (
    id                        BIGSERIAL PRIMARY KEY,
    asset_tag                 TEXT NOT NULL UNIQUE,
    name                      TEXT NOT NULL,
    category                  TEXT NOT NULL DEFAULT 'Streets & Sidewalks',
    location                  TEXT NOT NULL DEFAULT '',
    status                    TEXT NOT NULL DEFAULT 'operational'
        CONSTRAINT municipal_assets_status_allowed CHECK (status IN (
            'operational', 'needs_maintenance', 'out_of_service', 'retired'
        )),
    condition                 TEXT NOT NULL DEFAULT 'good'
        CONSTRAINT municipal_assets_condition_allowed CHECK (condition IN (
            'excellent', 'good', 'fair', 'poor', 'critical'
        )),
    manufacturer              TEXT NOT NULL DEFAULT '',
    model_serial              TEXT NOT NULL DEFAULT '',
    installed_date            DATE,
    warranty_expires          DATE,
    maintenance_interval_days INTEGER NOT NULL DEFAULT 0,
    last_maintained_at        DATE,
    next_maintenance_due      DATE,
    notes                     TEXT NOT NULL DEFAULT '',
    created_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE public_works_orders (
    id                  BIGSERIAL PRIMARY KEY,
    work_order_number   TEXT NOT NULL UNIQUE,
    source_complaint_id BIGINT REFERENCES complaints(id) ON DELETE SET NULL,
    category            TEXT NOT NULL DEFAULT 'Pothole / Street',
    asset_id            TEXT NOT NULL DEFAULT '',
    location            TEXT NOT NULL DEFAULT '',
    description         TEXT NOT NULL,
    priority            TEXT NOT NULL DEFAULT 'normal'
        CONSTRAINT public_works_orders_priority_allowed CHECK (priority IN (
            'low', 'normal', 'high', 'emergency', 'urgent'
        )),
    status              TEXT NOT NULL DEFAULT 'open'
        CONSTRAINT public_works_orders_status_allowed CHECK (status IN (
            'open', 'assigned', 'in_progress', 'completed', 'cancelled'
        )),
    assigned_crew       TEXT NOT NULL DEFAULT '',
    estimated_cost      TEXT NOT NULL DEFAULT '',
    reporter_name       TEXT NOT NULL DEFAULT '',
    reporter_email      TEXT NOT NULL DEFAULT '',
    completion_notes    TEXT NOT NULL DEFAULT '',
    completed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    latitude            DOUBLE PRECISION,
    longitude           DOUBLE PRECISION,
    asset_record_id     BIGINT REFERENCES municipal_assets(id) ON DELETE SET NULL
);
CREATE INDEX pwo_status_idx ON public_works_orders (status, id DESC);
CREATE INDEX idx_pwo_asset_record ON public_works_orders (asset_record_id);
-- Numbers are looked up ignoring case.
CREATE INDEX public_works_orders_number_upper_idx ON public_works_orders (UPPER(work_order_number));
"""

DEFAULT_ORDINANCE_PRESETS = [
    "Zoning / Land Use",
    "Property Maintenance / Nuisance",
    "Noise / Animal Control",
    "Sign / Right-of-Way",
    "Other / Unknown",
]


def check_finite_coord(v: float | None) -> float | None:
    if v is not None and not math.isfinite(v):
        raise ValueError("Coordinate must be a finite number")
    return v


def load_complaint_settings(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT code_citation, privacy_statute, max_compliance_days, ordinance_presets "
        "FROM complaint_settings WHERE id = 1"
    ).fetchone()
    if not row:
        return {
            "code_citation": "",
            "privacy_statute": "",
            "max_compliance_days": 60,
            "ordinance_presets": list(DEFAULT_ORDINANCE_PRESETS),
        }
    presets = [str(p).strip() for p in (row["ordinance_presets"] or []) if str(p).strip()]
    return {
        "code_citation": row["code_citation"] or "",
        "privacy_statute": row["privacy_statute"] or "",
        "max_compliance_days": int(row["max_compliance_days"]) if row["max_compliance_days"] is not None else 60,
        "ordinance_presets": presets or list(DEFAULT_ORDINANCE_PRESETS),
    }


def bootstrap() -> None:
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.COMPLAINTS_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)
        if is_demo_mode() and returned_row(conn.execute("SELECT COUNT(*) FROM public_works_orders"))[0] == 0:
            yr = city_today(conn).year
            for _idx, wo in enumerate((
                (f"WO-{yr}-0001", "Pothole / Street", "STR-MAIN-200", "200 Block Main Street", "Large pothole near storm drain inlet; patch crew scheduled.", "high", "assigned", "Streets Crew A"),
                (f"WO-{yr}-0002", "Streetlight", "LT-OAK-04", "Corner of Oak Ave & 4th St", "LED streetlamp flickering at dusk; inspect photocell.", "normal", "open", "Public Works"),
            ), start=1):
                conn.execute(
                    "INSERT INTO public_works_orders "
                    "(work_order_number, category, asset_id, location, description, priority, status, assigned_crew) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (work_order_number) DO NOTHING",
                    wo,
                )
