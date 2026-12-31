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

"""The tables of the PDF accessibility tools."""

from ..db.rows import Conn

TABLES = """
CREATE TABLE accessible_html_companions (
    id                BIGSERIAL PRIMARY KEY,
    source_type       TEXT NOT NULL
        CHECK (source_type IN (
            'agenda_document', 'agenda_packet', 'agenda_minutes', 'notice', 'codification', 'record'
        )),
    source_id         BIGINT NOT NULL,
    source_object_key TEXT NOT NULL DEFAULT '',
    source_sha256     TEXT NOT NULL DEFAULT '',
    source_page_count INTEGER NOT NULL DEFAULT 0,
    title             TEXT NOT NULL DEFAULT '',
    language          TEXT NOT NULL DEFAULT 'en-US',
    html_content      TEXT NOT NULL,
    plain_text        TEXT NOT NULL DEFAULT '',
    generation_method TEXT NOT NULL DEFAULT 'ocr_deterministic'
        CHECK (generation_method IN ('ocr_deterministic', 'ai_draft', 'manual')),
    used_ocr          BOOLEAN NOT NULL DEFAULT FALSE,
    ai_model          TEXT NOT NULL DEFAULT '',
    review_notes      JSONB NOT NULL DEFAULT '[]'::jsonb,
    status            TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'approved', 'stale', 'archived')),
    reviewed_by       TEXT NOT NULL DEFAULT '',
    reviewed_at       TIMESTAMPTZ,
    published_at      TIMESTAMPTZ,
    created_by        TEXT NOT NULL DEFAULT '',
    publication       TEXT NOT NULL DEFAULT 'alongside'
        CONSTRAINT accessible_html_companions_publication_allowed CHECK (publication IN ('alongside', 'web_only')),
    keep_pdf_reason   TEXT NOT NULL DEFAULT '',
    gaps              JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_type, source_id)
);
CREATE INDEX idx_a11y_companions_status ON accessible_html_companions (status, source_type);
CREATE INDEX idx_a11y_companions_source_sha ON accessible_html_companions (source_sha256) WHERE source_sha256 <> '';

CREATE TABLE pdf_triage_status (
    source_type    TEXT NOT NULL
        CHECK (source_type IN (
            'agenda_document', 'agenda_packet', 'agenda_minutes', 'notice', 'codification', 'record'
        )),
    source_id      BIGINT NOT NULL,
    triage_status  TEXT NOT NULL DEFAULT 'active'
        CHECK (triage_status IN ('active', 'archive_candidate', 'archived_exempt')),
    exempt_reason  TEXT NOT NULL DEFAULT '',
    source_sha256  TEXT NOT NULL DEFAULT '',
    updated_by     TEXT NOT NULL DEFAULT '',
    exemption_type TEXT NOT NULL DEFAULT ''
        CONSTRAINT pdf_triage_status_exemption_type_allowed CHECK (exemption_type IN ('', 'archived_web', 'preexisting_document')),
    document_date  DATE,
    conditions     JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source_type, source_id)
);
CREATE INDEX idx_pdf_triage_status ON pdf_triage_status (triage_status, source_type);

CREATE TABLE pdf_remediation_requests (
    id              BIGSERIAL PRIMARY KEY,
    source_type     TEXT NOT NULL DEFAULT '',
    source_id       BIGINT,
    document_title  TEXT NOT NULL,
    document_url    TEXT NOT NULL DEFAULT '',
    requester_name  TEXT NOT NULL DEFAULT '',
    requester_email TEXT NOT NULL DEFAULT '',
    notes           TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'in_progress', 'fulfilled', 'declined')),
    sla_target_days INTEGER NOT NULL DEFAULT 5,
    due_at          TIMESTAMPTZ,
    resolution_note TEXT NOT NULL DEFAULT '',
    resolved_by     TEXT NOT NULL DEFAULT '',
    resolved_at     TIMESTAMPTZ,
    requester_phone TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_pdf_remediation_requests_status ON pdf_remediation_requests (status, due_at);

CREATE TABLE pdf_accessibility_settings (
    id                   INTEGER PRIMARY KEY CHECK (id = 1),
    publish_policy       TEXT NOT NULL DEFAULT 'strict'
        CHECK (publish_policy IN ('advisory', 'strict')),
    remediation_sla_days INTEGER NOT NULL DEFAULT 5,
    updated_by           TEXT NOT NULL DEFAULT '',
    compliance_date      DATE NOT NULL DEFAULT '2028-04-26',
    contact_name         TEXT NOT NULL DEFAULT '',
    contact_title        TEXT NOT NULL DEFAULT '',
    contact_phone        TEXT NOT NULL DEFAULT '',
    contact_email        TEXT NOT NULL DEFAULT '',
    remediation_target   TEXT NOT NULL DEFAULT '',
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pdf_original_versions (
    id          BIGSERIAL PRIMARY KEY,
    source_type TEXT NOT NULL,
    source_id   BIGINT NOT NULL,
    object_key  TEXT NOT NULL,
    sha256      TEXT NOT NULL DEFAULT '',
    size_bytes  BIGINT NOT NULL DEFAULT 0,
    created_by      TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    repaired_sha256 TEXT NOT NULL DEFAULT ''
);
CREATE INDEX idx_pdf_original_versions_source ON pdf_original_versions (source_type, source_id);

CREATE TABLE pdf_human_reviews (
    source_type   TEXT NOT NULL,
    source_id     BIGINT NOT NULL,
    source_sha256 TEXT NOT NULL,
    reviewed_by   TEXT NOT NULL,
    note          TEXT NOT NULL DEFAULT '',
    reviewed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source_type, source_id)
);

CREATE TABLE pdf_conversions (
    source_type   TEXT NOT NULL,
    source_id     BIGINT NOT NULL,
    html_sha256   TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    used_ocr      BOOLEAN NOT NULL DEFAULT FALSE,
    warnings      JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source_type, source_id, html_sha256)
);
"""


def add_defaults(conn: Conn) -> None:
    conn.execute("INSERT INTO pdf_accessibility_settings (id, publish_policy, remediation_sla_days) VALUES (1, 'strict', 5)")
