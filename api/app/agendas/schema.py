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

"""Staff agenda management and supporting document object storage."""
"""Agenda database schema, constants, and seed bootstrap."""
import json
import logging
import re
from dataclasses import dataclass

from psycopg import sql

from ..db import pool
from ..storage import document_bucket, document_storage
from .. import storage, tenancy
from ..locks import AdvisoryLock
from ..tenancy import get_current_tenant_schema, tenant_context
from .. import migrations
from ..rows import returned_row

logger = logging.getLogger(__name__)


@dataclass
class CopySource:
    bucket_name: str
    object_name: str


STAFF_ROLES = {"admin_staff", "admin"}
DEFAULT_BODIES = ["City Council", "Parks Committee", "Planning Commission"]
DEFAULT_SECTIONS = ["Opening", "Consent", "Old Business", "New Business", "Public Hearing", "Closing"]
DEFAULT_CATEGORIES = [
    {"name": "In-Progress Agendas", "warn_on_leave": False},
    {"name": "Finalized Agendas", "warn_on_leave": True},
]

ALLOWED_DOCS = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".csv": "text/csv",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
_ZIP_EXTS = {".docx", ".xlsx", ".pptx"}
_TEXT_EXTS = {".csv", ".txt", ".md"}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
MAX_DOC_BYTES = 100 * 1024 * 1024
SCHEMA = """
CREATE TABLE IF NOT EXISTS agendas (
    id            BIGSERIAL PRIMARY KEY,
    title         TEXT NOT NULL,
    body          TEXT NOT NULL DEFAULT '',
    meeting_date  DATE,
    meeting_time  TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'in_progress',
    finalized_at  TIMESTAMPTZ,
    created_by    BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS body TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS meeting_time TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS finalized_at TIMESTAMPTZ;
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS minutes_attendance TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS minutes_notes TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS media_url TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS media_type TEXT NOT NULL DEFAULT '';
-- Text alternatives for the meeting recording. "confirmed" means staff checked them for this recording.
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS media_transcript TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS media_captions_vtt TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS media_captions_name TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS media_captions_confirmed BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS minutes_status TEXT NOT NULL DEFAULT 'draft';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS amended_at TIMESTAMPTZ;
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS uploaded_packet_key TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS uploaded_packet_name TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS uploaded_packet_text TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS uploaded_minutes_key TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS uploaded_minutes_name TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS uploaded_minutes_text TEXT NOT NULL DEFAULT '';
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS scheduled_publish_at TIMESTAMPTZ;
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS live_item_id BIGINT;
ALTER TABLE agendas ADD COLUMN IF NOT EXISTS live_board_active BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS agendas_pdf_fts_idx ON agendas USING GIN (
    to_tsvector(
        'english',
        coalesce(title, '') || ' ' || coalesce(body, '') || ' ' ||
        coalesce(uploaded_packet_text, '') || ' ' || coalesce(uploaded_minutes_text, '')
    )
);
CREATE TABLE IF NOT EXISTS agenda_items (
    id                  BIGSERIAL PRIMARY KEY,
    agenda_id           BIGINT REFERENCES agendas(id) ON DELETE CASCADE,
    position            INTEGER NOT NULL,
    title               TEXT NOT NULL,
    description         TEXT NOT NULL DEFAULT '',
    section             TEXT NOT NULL DEFAULT '',
    presenter           TEXT NOT NULL DEFAULT '',
    recommended_motion  TEXT NOT NULL DEFAULT '',
    fiscal_impact       TEXT NOT NULL DEFAULT '',
    revision_status     TEXT NOT NULL DEFAULT '',
    target_body         TEXT NOT NULL DEFAULT '',
    target_date         DATE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE agenda_items ALTER COLUMN agenda_id DROP NOT NULL;
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS target_body TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS target_date DATE;
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS todo_status TEXT NOT NULL DEFAULT 'open';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS assigned_to TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS recurrence TEXT NOT NULL DEFAULT 'none';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS recurrence_month INTEGER;
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS source_agenda_id BIGINT REFERENCES agendas(id) ON DELETE SET NULL;
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS source_item_id BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL;
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ;
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS folder TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS backlog_agenda_links (
    backlog_item_id BIGINT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
    agenda_id       BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (backlog_item_id, agenda_id)
);
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS section TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS presenter TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS recommended_motion TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS fiscal_impact TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS revision_status TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS minutes_action TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS minutes_motion_by TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS minutes_second_by TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS minutes_vote TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS minutes_notes TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS video_timestamp TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS minutes_roll_call JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS ordinance_number TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS agenda_speakers (
    id                  BIGSERIAL PRIMARY KEY,
    agenda_id           BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    agenda_item_id      BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    speaker_name        TEXT NOT NULL,
    organization        TEXT NOT NULL DEFAULT '',
    email               TEXT NOT NULL DEFAULT '',
    phone               TEXT NOT NULL DEFAULT '',
    stance              TEXT NOT NULL DEFAULT 'neutral',
    topic_note          TEXT NOT NULL DEFAULT '',
    queue_order         INTEGER NOT NULL DEFAULT 1,
    status              TEXT NOT NULL DEFAULT 'waiting',
    speaking_seconds    INTEGER NOT NULL DEFAULT 180,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE agenda_speakers ADD COLUMN IF NOT EXISTS client_key TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS idx_agenda_speakers_agenda ON agenda_speakers(agenda_id, queue_order, id);
CREATE TABLE IF NOT EXISTS agenda_public_comments (
    id              BIGSERIAL PRIMARY KEY,
    agenda_id       BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    agenda_item_id  BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    author_user_id  BIGINT REFERENCES users(id) ON DELETE SET NULL,
    author_name     TEXT NOT NULL,
    author_email    TEXT NOT NULL DEFAULT '',
    author_address  TEXT NOT NULL DEFAULT '',
    body            TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'approved',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS agenda_comments_agenda_idx ON agenda_public_comments(agenda_id, id DESC);
CREATE INDEX IF NOT EXISTS agenda_items_agenda_idx ON agenda_items(agenda_id, position);
CREATE TABLE IF NOT EXISTS agenda_status_log (
    id              BIGSERIAL PRIMARY KEY,
    agenda_id       BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    action          TEXT NOT NULL,
    actor_username  TEXT NOT NULL DEFAULT '',
    note            TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS agenda_status_log_idx ON agenda_status_log(agenda_id, created_at DESC, id DESC);
CREATE TABLE IF NOT EXISTS agenda_templates (
    id            BIGSERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    body          TEXT NOT NULL DEFAULT '',
    meeting_time  TEXT NOT NULL DEFAULT '',
    items         JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS document_templates (
    id            BIGSERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    doc_kind      TEXT NOT NULL DEFAULT 'resolution',
    description   TEXT NOT NULL DEFAULT '',
    body_template TEXT NOT NULL DEFAULT '',
    is_system     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS agenda_documents (
    id              BIGSERIAL PRIMARY KEY,
    agenda_item_id  BIGINT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
    position        INTEGER NOT NULL,
    title           TEXT NOT NULL,
    filename        TEXT NOT NULL,
    content_type    TEXT NOT NULL,
    size_bytes      BIGINT NOT NULL,
    sha256          TEXT NOT NULL,
    object_key      TEXT NOT NULL,
    uploaded_by     BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE agenda_documents ADD COLUMN IF NOT EXISTS alt_text TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS agenda_docs_item_idx ON agenda_documents(agenda_item_id, position);
CREATE TABLE IF NOT EXISTS council_submissions (
    id                 BIGSERIAL PRIMARY KEY,
    submitted_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    submitted_username TEXT NOT NULL DEFAULT '',
    title              TEXT NOT NULL,
    description        TEXT NOT NULL DEFAULT '',
    section            TEXT NOT NULL DEFAULT '',
    recommended_motion TEXT NOT NULL DEFAULT '',
    fiscal_impact      TEXT NOT NULL DEFAULT '',
    target_date        DATE,
    target_note        TEXT NOT NULL DEFAULT '',
    status             TEXT NOT NULL DEFAULT 'pending',
    accepted_agenda_id BIGINT REFERENCES agendas(id) ON DELETE SET NULL,
    accepted_item_id   BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    reviewed_by        BIGINT REFERENCES users(id) ON DELETE SET NULL,
    reviewed_username  TEXT NOT NULL DEFAULT '',
    review_note        TEXT NOT NULL DEFAULT '',
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at        TIMESTAMPTZ
);
ALTER TABLE council_submissions ADD COLUMN IF NOT EXISTS target_agenda_id BIGINT REFERENCES agendas(id) ON DELETE SET NULL;
CREATE TABLE IF NOT EXISTS council_submission_documents (
    id                BIGSERIAL PRIMARY KEY,
    submission_id     BIGINT NOT NULL REFERENCES council_submissions(id) ON DELETE CASCADE,
    title             TEXT NOT NULL,
    filename          TEXT NOT NULL,
    content_type      TEXT NOT NULL,
    size_bytes        BIGINT NOT NULL,
    sha256            TEXT NOT NULL,
    object_key        TEXT NOT NULL,
    uploaded_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    uploaded_username TEXT NOT NULL DEFAULT '',
    approval_status   TEXT NOT NULL DEFAULT 'approved',
    reviewed_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    reviewed_username TEXT NOT NULL DEFAULT '',
    agenda_doc_id     BIGINT REFERENCES agenda_documents(id) ON DELETE SET NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS council_sub_docs_idx ON council_submission_documents(submission_id, id);
CREATE TABLE IF NOT EXISTS agenda_preferences (
    id                         INTEGER PRIMARY KEY CHECK (id = 1),
    include_item_cover_sheets  BOOLEAN NOT NULL DEFAULT TRUE,
    include_page_numbers       BOOLEAN NOT NULL DEFAULT TRUE,
    city_name                  TEXT NOT NULL DEFAULT '',
    meeting_location           TEXT NOT NULL DEFAULT '',
    meeting_time               TEXT NOT NULL DEFAULT '',
    other_notes                TEXT NOT NULL DEFAULT '',
    footer_disclosures         TEXT NOT NULL DEFAULT '',
    bodies                     JSONB NOT NULL DEFAULT '["City Council", "Parks Committee", "Planning Commission"]'::jsonb,
    sections                   JSONB NOT NULL DEFAULT '["Opening", "Consent", "Old Business", "New Business", "Public Hearing", "Closing"]'::jsonb,
    categories                 JSONB NOT NULL DEFAULT '[{"name": "In-Progress Agendas", "warn_on_leave": false}, {"name": "Finalized Agendas", "warn_on_leave": true}]'::jsonb,
    city_logo_key              TEXT NOT NULL DEFAULT '',
    city_title                 TEXT NOT NULL DEFAULT '',
    updated_at                 TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS include_page_numbers BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS city_name TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS city_timezone TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS meeting_location TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS meeting_time TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS other_notes TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS footer_disclosures TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS bodies JSONB NOT NULL DEFAULT '["City Council", "Parks Committee", "Planning Commission"]'::jsonb;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS sections JSONB NOT NULL DEFAULT '["Opening", "Consent", "Old Business", "New Business", "Public Hearing", "Closing"]'::jsonb;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS categories JSONB NOT NULL DEFAULT '[{"name": "In-Progress Agendas", "warn_on_leave": false}, {"name": "Finalized Agendas", "warn_on_leave": true}]'::jsonb;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS city_logo_key TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS hero_image_key TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS city_title TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS backup_reminder_days INTEGER NOT NULL DEFAULT 0;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS last_backup_at TIMESTAMPTZ;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS posting_notice_hours INTEGER NOT NULL DEFAULT 72;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS alert_enabled BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS alert_level TEXT NOT NULL DEFAULT 'danger';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS alert_title TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS alert_message TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS alert_link_url TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS alert_link_label TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS footer_text TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS city_website_url TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS city_website_label TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS directory_url TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS directory_label TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS theme_primary TEXT NOT NULL DEFAULT '#2563eb';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS theme_secondary TEXT NOT NULL DEFAULT '#1d4ed8';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS theme_tint TEXT NOT NULL DEFAULT '#e6f0ff';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS theme_bg TEXT NOT NULL DEFAULT '#f3f5f8';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS theme_surface TEXT NOT NULL DEFAULT '#ffffff';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS theme_header_bg TEXT NOT NULL DEFAULT '#ffffff';
-- Blank means the footer takes a dark shade of the primary color.
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS theme_footer_bg TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS footer_important_numbers TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS home_heading TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS home_intro_body TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS home_blog_enabled BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS home_blog_count INTEGER NOT NULL DEFAULT 3;
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS home_blog_style TEXT NOT NULL DEFAULT 'cards';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS home_blog_position TEXT NOT NULL DEFAULT 'below_services';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS home_blog_heading TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN IF NOT EXISTS home_hidden_cards JSONB NOT NULL DEFAULT '[]'::jsonb;
"""

TABLES = """
CREATE TABLE agendas (
    id                       BIGSERIAL PRIMARY KEY,
    title                    TEXT NOT NULL,
    body                     TEXT NOT NULL DEFAULT '',
    meeting_date             DATE,
    meeting_time             TEXT NOT NULL DEFAULT '',
    status                   TEXT NOT NULL DEFAULT 'in_progress',
    finalized_at             TIMESTAMPTZ,
    created_by               BIGINT REFERENCES users(id) ON DELETE SET NULL,
    minutes_attendance       TEXT NOT NULL DEFAULT '',
    minutes_notes            TEXT NOT NULL DEFAULT '',
    media_url                TEXT NOT NULL DEFAULT '',
    media_type               TEXT NOT NULL DEFAULT '',
    -- Text alternatives for the meeting recording. "confirmed" means staff checked them for this recording.
    media_transcript         TEXT NOT NULL DEFAULT '',
    media_captions_vtt       TEXT NOT NULL DEFAULT '',
    media_captions_name      TEXT NOT NULL DEFAULT '',
    media_captions_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    minutes_status           TEXT NOT NULL DEFAULT 'draft'
        CONSTRAINT agendas_minutes_status_allowed CHECK (minutes_status IN ('draft', 'approved')),
    amended_at               TIMESTAMPTZ,
    uploaded_packet_key      TEXT NOT NULL DEFAULT '',
    uploaded_packet_name     TEXT NOT NULL DEFAULT '',
    uploaded_packet_text     TEXT NOT NULL DEFAULT '',
    uploaded_minutes_key     TEXT NOT NULL DEFAULT '',
    uploaded_minutes_name    TEXT NOT NULL DEFAULT '',
    uploaded_minutes_text    TEXT NOT NULL DEFAULT '',
    scheduled_publish_at     TIMESTAMPTZ,
    live_item_id             BIGINT,
    live_board_active        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agendas_pdf_fts_idx ON agendas USING GIN (
    to_tsvector(
        'english',
        coalesce(title, '') || ' ' || coalesce(body, '') || ' ' ||
        coalesce(uploaded_packet_text, '') || ' ' || coalesce(uploaded_minutes_text, '')
    )
);

CREATE TABLE agenda_items (
    id                 BIGSERIAL PRIMARY KEY,
    agenda_id          BIGINT REFERENCES agendas(id) ON DELETE CASCADE,
    position           INTEGER NOT NULL,
    title              TEXT NOT NULL,
    description        TEXT NOT NULL DEFAULT '',
    section            TEXT NOT NULL DEFAULT '',
    presenter          TEXT NOT NULL DEFAULT '',
    recommended_motion TEXT NOT NULL DEFAULT '',
    fiscal_impact      TEXT NOT NULL DEFAULT '',
    revision_status    TEXT NOT NULL DEFAULT ''
        CONSTRAINT agenda_items_revision_status_allowed CHECK (revision_status IN ('', 'revised', 'addendum')),
    target_body        TEXT NOT NULL DEFAULT '',
    target_date        DATE,
    todo_status        TEXT NOT NULL DEFAULT 'open'
        CONSTRAINT agenda_items_todo_status_allowed CHECK (todo_status IN ('', 'open', 'in_progress', 'done')),
    assigned_to        TEXT NOT NULL DEFAULT '',
    recurrence         TEXT NOT NULL DEFAULT 'none'
        CONSTRAINT agenda_items_recurrence_allowed CHECK (recurrence IN (
            'none', 'every_agenda', 'monthly', 'quarterly', 'yearly', 'first_agenda_month'
        )),
    recurrence_month   INTEGER,
    source_agenda_id   BIGINT REFERENCES agendas(id) ON DELETE SET NULL,
    source_item_id     BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    completed_at       TIMESTAMPTZ,
    folder             TEXT NOT NULL DEFAULT '',
    minutes_action     TEXT NOT NULL DEFAULT '',
    minutes_motion_by  TEXT NOT NULL DEFAULT '',
    minutes_second_by  TEXT NOT NULL DEFAULT '',
    minutes_vote       TEXT NOT NULL DEFAULT '',
    minutes_notes      TEXT NOT NULL DEFAULT '',
    video_timestamp    TEXT NOT NULL DEFAULT '',
    minutes_roll_call  JSONB NOT NULL DEFAULT '[]'::jsonb,
    ordinance_number   TEXT NOT NULL DEFAULT '',
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_items_agenda_idx ON agenda_items (agenda_id, position);
CREATE INDEX agenda_items_source_item_idx ON agenda_items (source_item_id) WHERE source_item_id IS NOT NULL;
ALTER TABLE agendas ADD CONSTRAINT agendas_live_item_id_fkey
    FOREIGN KEY (live_item_id) REFERENCES agenda_items(id) ON DELETE SET NULL DEFERRABLE INITIALLY IMMEDIATE;

CREATE TABLE backlog_agenda_links (
    backlog_item_id BIGINT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
    agenda_id       BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (backlog_item_id, agenda_id)
);

CREATE TABLE agenda_speakers (
    id               BIGSERIAL PRIMARY KEY,
    agenda_id        BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    agenda_item_id   BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    speaker_name     TEXT NOT NULL,
    organization     TEXT NOT NULL DEFAULT '',
    email            TEXT NOT NULL DEFAULT '',
    phone            TEXT NOT NULL DEFAULT '',
    stance           TEXT NOT NULL DEFAULT 'neutral'
        CONSTRAINT agenda_speakers_stance_allowed CHECK (stance IN ('in_favor', 'opposed', 'neutral')),
    topic_note       TEXT NOT NULL DEFAULT '',
    queue_order      INTEGER NOT NULL DEFAULT 1,
    status           TEXT NOT NULL DEFAULT 'waiting'
        CONSTRAINT agenda_speakers_status_allowed CHECK (status IN (
            'waiting', 'speaking', 'completed', 'skipped', 'cancelled'
        )),
    speaking_seconds INTEGER NOT NULL DEFAULT 180,
    client_key       TEXT NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_agenda_speakers_agenda ON agenda_speakers (agenda_id, queue_order, id);

CREATE TABLE agenda_public_comments (
    id             BIGSERIAL PRIMARY KEY,
    agenda_id      BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    agenda_item_id BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    author_user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    author_name    TEXT NOT NULL,
    author_email   TEXT NOT NULL DEFAULT '',
    author_address TEXT NOT NULL DEFAULT '',
    body           TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'approved'
        CONSTRAINT agenda_public_comments_status_allowed CHECK (status IN ('approved', 'hidden')),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_comments_agenda_idx ON agenda_public_comments (agenda_id, id DESC);

CREATE TABLE agenda_status_log (
    id             BIGSERIAL PRIMARY KEY,
    agenda_id      BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    action         TEXT NOT NULL,
    actor_username TEXT NOT NULL DEFAULT '',
    note           TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_status_log_idx ON agenda_status_log (agenda_id, created_at DESC, id DESC);

CREATE TABLE agenda_templates (
    id           BIGSERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    body         TEXT NOT NULL DEFAULT '',
    meeting_time TEXT NOT NULL DEFAULT '',
    items        JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE document_templates (
    id            BIGSERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    doc_kind      TEXT NOT NULL DEFAULT 'resolution',
    description   TEXT NOT NULL DEFAULT '',
    body_template TEXT NOT NULL DEFAULT '',
    is_system     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE agenda_documents (
    id             BIGSERIAL PRIMARY KEY,
    agenda_item_id BIGINT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
    position       INTEGER NOT NULL,
    title          TEXT NOT NULL,
    filename       TEXT NOT NULL,
    content_type   TEXT NOT NULL,
    size_bytes     BIGINT NOT NULL,
    sha256         TEXT NOT NULL,
    object_key     TEXT NOT NULL,
    uploaded_by    BIGINT REFERENCES users(id) ON DELETE SET NULL,
    alt_text       TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_docs_item_idx ON agenda_documents (agenda_item_id, position);

CREATE TABLE council_submissions (
    id                 BIGSERIAL PRIMARY KEY,
    submitted_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    submitted_username TEXT NOT NULL DEFAULT '',
    title              TEXT NOT NULL,
    description        TEXT NOT NULL DEFAULT '',
    section            TEXT NOT NULL DEFAULT '',
    recommended_motion TEXT NOT NULL DEFAULT '',
    fiscal_impact      TEXT NOT NULL DEFAULT '',
    target_date        DATE,
    target_note        TEXT NOT NULL DEFAULT '',
    status             TEXT NOT NULL DEFAULT 'pending'
        CONSTRAINT council_submissions_status_allowed CHECK (status IN ('pending', 'accepted', 'declined')),
    accepted_agenda_id BIGINT REFERENCES agendas(id) ON DELETE SET NULL,
    accepted_item_id   BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    reviewed_by        BIGINT REFERENCES users(id) ON DELETE SET NULL,
    reviewed_username  TEXT NOT NULL DEFAULT '',
    review_note        TEXT NOT NULL DEFAULT '',
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at        TIMESTAMPTZ,
    target_agenda_id   BIGINT REFERENCES agendas(id) ON DELETE SET NULL
);
CREATE INDEX council_submissions_submitter_idx ON council_submissions (submitted_by);

CREATE TABLE council_submission_documents (
    id                BIGSERIAL PRIMARY KEY,
    submission_id     BIGINT NOT NULL REFERENCES council_submissions(id) ON DELETE CASCADE,
    title             TEXT NOT NULL,
    filename          TEXT NOT NULL,
    content_type      TEXT NOT NULL,
    size_bytes        BIGINT NOT NULL,
    sha256            TEXT NOT NULL,
    object_key        TEXT NOT NULL,
    uploaded_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    uploaded_username TEXT NOT NULL DEFAULT '',
    approval_status   TEXT NOT NULL DEFAULT 'approved'
        CONSTRAINT council_submission_documents_approval_status_allowed CHECK (approval_status IN (
            'pending', 'approved', 'declined'
        )),
    reviewed_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    reviewed_username TEXT NOT NULL DEFAULT '',
    agenda_doc_id     BIGINT REFERENCES agenda_documents(id) ON DELETE SET NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at       TIMESTAMPTZ
);
CREATE INDEX council_sub_docs_idx ON council_submission_documents (submission_id, id);

CREATE TABLE agenda_preferences (
    id                        INTEGER PRIMARY KEY CHECK (id = 1),
    include_item_cover_sheets BOOLEAN NOT NULL DEFAULT TRUE,
    include_page_numbers      BOOLEAN NOT NULL DEFAULT TRUE,
    meeting_location          TEXT NOT NULL DEFAULT '',
    meeting_time              TEXT NOT NULL DEFAULT '',
    other_notes               TEXT NOT NULL DEFAULT '',
    footer_disclosures        TEXT NOT NULL DEFAULT '',
    bodies                    JSONB NOT NULL DEFAULT '["City Council", "Parks Committee", "Planning Commission"]'::jsonb,
    sections                  JSONB NOT NULL DEFAULT '["Opening", "Consent", "Old Business", "New Business", "Public Hearing", "Closing"]'::jsonb,
    categories                JSONB NOT NULL DEFAULT '[{"name": "In-Progress Agendas", "warn_on_leave": false}, {"name": "Finalized Agendas", "warn_on_leave": true}]'::jsonb,
    posting_notice_hours      INTEGER NOT NULL DEFAULT 72,
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE agenda_packet_queue (
    agenda_id       BIGINT PRIMARY KEY REFERENCES agendas(id) ON DELETE CASCADE,
    queued_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT NOT NULL DEFAULT ''
);
"""

def extract_pdf_text(data: bytes, max_chars: int = 500_000) -> str:
    """Extract plain text from PDF bytes using PyMuPDF, capped at max_chars."""
    if not data:
        return ""
    try:
        # Imported here: slow to load.
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            chunks: list[str] = []
            total = 0
            for page in doc:
                txt = page.get_text("text") or ""
                if txt:
                    chunks.append(txt)
                    total += len(txt) + 1
                    if total >= max_chars:
                        break
            return "\n".join(chunks).strip()[:max_chars]
        finally:
            doc.close()
    except Exception:
        logger.warning("Could not read the text of a PDF", exc_info=True)
        return ""


def _backfill_uploaded_pdf_text() -> None:
    """Populate extracted text for any existing uploaded agenda packet/minutes PDFs."""
    try:
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT id, uploaded_packet_key, uploaded_packet_text, "
                "       uploaded_minutes_key, uploaded_minutes_text "
                "FROM agendas "
                "WHERE (uploaded_packet_key != '' AND uploaded_packet_text = '') "
                "   OR (uploaded_minutes_key != '' AND uploaded_minutes_text = '')"
            ).fetchall()
        if not rows:
            return
        client = document_storage()
        bucket = document_bucket()
        for r in rows:
            ag_id = r["id"]
            p_key, p_txt = r["uploaded_packet_key"], r["uploaded_packet_text"]
            m_key, m_txt = r["uploaded_minutes_key"], r["uploaded_minutes_text"]
            updates: dict[str, str] = {}
            for key, cur_txt, col in (
                (p_key, p_txt, "uploaded_packet_text"),
                (m_key, m_txt, "uploaded_minutes_text"),
            ):
                if key and not cur_txt:
                    try:
                        obj = client.get_object(bucket, key)
                        try:
                            raw = storage.read_object_limited(obj, 100 * 1024 * 1024)
                        finally:
                            obj.close()
                            obj.release_conn()
                        extracted = (extract_pdf_text(raw) or "").replace("\x00", "")
                        if extracted:
                            updates[col] = extracted
                    except Exception:
                        logger.warning("Could not extract the text of a stored PDF", exc_info=True)
                        continue
            if updates:
                sets = sql.SQL(", ").join(
                    sql.SQL("{} = %s").format(sql.Identifier(col)) for col in updates
                )
                with pool.connection() as conn:
                    conn.execute(
                        sql.SQL("UPDATE agendas SET {} WHERE id = %s").format(sets),
                        (*updates.values(), ag_id),
                    )
    except Exception:
        logger.warning("Uploaded PDF text backfill failed", exc_info=True)


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AGENDAS_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)
        conn.execute(
            "INSERT INTO agenda_preferences (id, include_item_cover_sheets) "
            "VALUES (1, TRUE) ON CONFLICT (id) DO NOTHING"
        )
        needs_pdf_backfill = conn.execute(
            "SELECT 1 FROM agendas "
            "WHERE (uploaded_packet_key != '' AND uploaded_packet_text = '') "
            "   OR (uploaded_minutes_key != '' AND uploaded_minutes_text = '') LIMIT 1"
        ).fetchone() is not None
        conn.execute(
            "UPDATE agendas SET status = 'In-Progress Agendas' WHERE status = 'in_progress'"
        )
        conn.execute(
            "UPDATE agendas SET status = 'Finalized Agendas' WHERE status = 'finalized'"
        )
        tpl_cnt = returned_row(conn.execute("SELECT COUNT(*) FROM agenda_templates"))[0]
        if tpl_cnt == 0:
            default_items = [
                {"section": "Opening", "title": "Call to Order & Pledge of Allegiance", "description": "", "presenter": "Mayor", "recommended_motion": "", "fiscal_impact": ""},
                {"section": "Opening", "title": "Roll Call & Approval of Agenda", "description": "", "presenter": "City Clerk", "recommended_motion": "Move to approve the agenda as presented.", "fiscal_impact": "None"},
                {"section": "Public Input", "title": "Public Comment", "description": "Members of the public may address the Council for up to 3 minutes.", "presenter": "", "recommended_motion": "", "fiscal_impact": ""},
                {"section": "Consent Agenda", "title": "Approval of Prior Meeting Minutes", "description": "", "presenter": "City Clerk", "recommended_motion": "Move to approve the Consent Agenda.", "fiscal_impact": "None"},
                {"section": "New Business", "title": "Staff Reports & Resolutions", "description": "", "presenter": "City Manager", "recommended_motion": "", "fiscal_impact": ""},
                {"section": "Closing", "title": "Adjournment", "description": "", "presenter": "Mayor", "recommended_motion": "Move to adjourn.", "fiscal_impact": ""},
            ]
            conn.execute(
                "INSERT INTO agenda_templates (name, body, meeting_time, items) VALUES (%s, %s, %s, %s::jsonb)",
                ("Regular City Council Meeting", "City Council", "18:30", json.dumps(default_items)),
            )

        lmc_templates = [
            (
                "Standard Resolution",
                "resolution",
                "League of Minnesota Cities model resolution with centered bold header, WHEREAS recitals, and BE IT RESOLVED clause.",
                "[center]**RESOLUTION NO. {{doc_number}}**[/center]\n\n"
                "[center]**A Resolution {{title}}**[/center]\n\n"
                "WHEREAS, [insert reasons for supporting the need for the resolution in separate whereas clauses].\n\n"
                "**NOW THEREFORE,** BE IT RESOLVED BY THE CITY COUNCIL OF THE CITY OF {{city_name}}, MINNESOTA AS FOLLOWS:\n\n"
                "Describe the substance of the resolution or the action being taken.\n\n"
                "Passed by the City Council of {{city_name}}, Minnesota this {{meeting_date}}.",
            ),
            (
                "Standard Ordinance",
                "ordinance",
                "League of Minnesota Cities model ordinance with Findings & Purpose, Sections, Repeal, Penalty alternates, and Effective Date.",
                "[center]**ORDINANCE NO. {{doc_number}}**[/center]\n\n"
                "[center]**An Ordinance {{title}}**[/center]\n\n"
                "**Findings and Purpose:**\n\n"
                "The City Council of the City of {{city_name}}, Minnesota ordains:\n\n"
                "**Section 1.**\n"
                "[Definitions, if any words or phrases used in the ordinance need defining.]\n\n"
                "**Section 2.**\n"
                "[General provisions stated in separate sections and subsections in logical order.]\n\n"
                "Section [insert section number here]. **Repeal.** (Repeal any prior inconsistent ordinance by referring to its number, title, and adoption date.)\n\n"
                "Section [insert section number here]. **Penalty.**\n"
                "Alternate 1. Any person violating any provision of this ordinance shall, upon conviction, be punished by a fine not exceeding $1,000 or by imprisonment for a period not exceeding 90 days, or both, plus, in either case, the costs of prosecution.\n\n"
                "Alternate 2. Any person who violates any provision of this ordinance shall, upon conviction, be punished by a fine of not more than $300.\n\n"
                "**Section 3.**\n"
                "**Effective date.** This ordinance becomes effective on {{effective_date}} from and after its passage and publication.\n\n"
                "Passed by the City Council of {{city_name}}, Minnesota, this {{meeting_date}}.",
            ),
            (
                "Amending an Existing Ordinance",
                "ordinance",
                "League of Minnesota Cities model ordinance for amending an existing ordinance or section.",
                "[center]**ORDINANCE NO. {{doc_number}}**[/center]\n\n"
                "**An Ordinance Amending Ordinance No. [Insert Ordinance No. here] Adopted on [Insert Date Adopted Here], and Titled “An Ordinance Relating To {{title}}”**\n\n"
                "The City Council of the City of {{city_name}}, Minnesota ordains:\n\n"
                "**Section 1.**\n"
                "Ordinance No. [insert number here] adopted on [insert date adopted here] and titled “An ordinance [insert ordinance title here]” is amended to read:\n\n"
                "**Section 2.**\n"
                "[Repeat the ordinance, section, or subsection as it will read when amended.]\n\n"
                "**Section 3.**\n"
                "This ordinance becomes effective on {{effective_date}} from and after its passage and publication.\n\n"
                "Passed by the City Council of {{city_name}}, Minnesota, this {{meeting_date}}.",
            ),
            (
                "Adopting a City Code",
                "ordinance",
                "League of Minnesota Cities model ordinance enacting and adopting a City Code of Ordinances (Minn. Stat. §§ 415.02, 415.021).",
                "[center]**ORDINANCE NO. {{doc_number}}**[/center]\n\n"
                "**An Ordinance enacting a Code of ordinances for the City of {{city_name}}, Minnesota Amending, Restating, Revising, Updating, codifying, and compiling certain ordinances of the City Dealing with the Subjects Embraced in the Code of Ordinances, and Providing Penalties for the Violation of the Code of Ordinances**\n\n"
                "WHEREAS Minnesota Statutes §§ 415.02 and 415.021 authorize the city to cause its ordinances to be codified and printed in a book, now therefore:\n\n"
                "The City Council of the City of {{city_name}}, Minnesota ordains:\n\n"
                "**Section 1.**\n"
                "The general ordinances of the city as amended, restated, revised, updated, codified, and compiled in book form, including penalties for the violations of various provisions thereof, are adopted and shall constitute the Code of Ordinances of the City of {{city_name}}. This Code of Ordinances also adopts, by reference, certain statutes and administrative rules of the State of Minnesota as named in the Code of Ordinances.\n\n"
                "**Section 2.**\n"
                "The Code of Ordinances as adopted in Section 1 shall consist of the following titles:\n\n"
                "**Section 3.**\n"
                "All prior ordinances pertaining to subjects treated in the Code of Ordinances shall be deemed repealed from and after the effective date of this ordinance, except as they are included and re-ordained in whole or in part in the Code of Ordinances; provided this repeal shall not affect any offense committed or penalty incurred, or any right established prior to the effective date of this ordinance, nor shall this repeal affect the provisions of ordinances levying taxes; appropriating money; annexing or detaching territory; establishing franchises; granting special rights to certain persons; authorizing public improvements; authorizing the issuance of bonds or borrowing of money; authorizing the purchase or sale of real or personal property; granting or accepting easements, plat or dedication of land to public use; or vacating or setting the boundaries of streets or other public places; nor shall this repeal affect any other ordinance of a temporary or special nature or pertaining to subjects not contained in or covered by the Code of Ordinances. All fees established in prior ordinances shall remain in effect unless amended in this Code of Ordinances, or until an ordinance adopting a fee schedule is adopted or amended.\n\n"
                "**Section 4.**\n"
                "This ordinance adopting the Code of Ordinances shall be a sufficient publication of any ordinance included in it and not previously published in the city’s official newspaper. The city clerk shall cause a substantial quantity of the Code of Ordinances to be printed for general distribution to the public at actual cost, and shall furnish a copy of the Code of Ordinances to the County Law Library or its designated depository. The official copy of this Code of Ordinances shall be marked and be kept in the office of the city clerk.\n\n"
                "**Section 5.**\n"
                "The Code of Ordinances is declared to be prima facie evidence of the law of the city and shall be received in evidence as provided by Minnesota Statutes by the courts of the State of Minnesota.\n\n"
                "**Section 6.**\n"
                "This ordinance adopting the Code of Ordinances, and the Code of Ordinances itself, shall take effect upon publication of this ordinance in the city’s official newspaper.\n\n"
                "Passed by the City Council of {{city_name}}, Minnesota, this {{meeting_date}}.",
            ),
        ]
        for name, kind, desc, body_tpl in lmc_templates:
            existing_tpl = conn.execute(
                "SELECT id, is_system FROM document_templates WHERE name = %s",
                (name,),
            ).fetchone()
            if existing_tpl is None:
                conn.execute(
                    "INSERT INTO document_templates (name, doc_kind, description, body_template, is_system) "
                    "VALUES (%s, %s, %s, %s, TRUE)",
                    (name, kind, desc, body_tpl),
                )
            elif existing_tpl["is_system"]:
                conn.execute(
                    "UPDATE document_templates SET doc_kind = %s, description = %s, body_template = %s "
                    "WHERE id = %s",
                    (kind, desc, body_tpl, existing_tpl["id"]),
                )

        doc_tpl_cnt = returned_row(conn.execute("SELECT COUNT(*) FROM document_templates"))[0]
        if doc_tpl_cnt <= len(lmc_templates):
            extra_doc_templates = [
                (
                    "Mayoral Proclamation",
                    "proclamation",
                    "Ceremonial proclamation for community recognition or awareness.",
                    "WHEREAS, {{city_name}} recognizes the contributions and importance of {{title}};\n\n"
                    "NOW, THEREFORE, I, Mayor of {{city_name}}, do hereby proclaim {{title}} on this {{meeting_date}}, and encourage all residents to observe this occasion.",
                    True,
                ),
                (
                    "Staff Report / Memo",
                    "memo",
                    "Structured staff memorandum with background, fiscal impact, and recommendation.",
                    "TO: Mayor and City Council, {{city_name}}\n"
                    "DATE: {{meeting_date}}\n"
                    "SUBJECT: {{title}}\n\n"
                    "BACKGROUND:\nProvide relevant context, history, and staff analysis.\n\n"
                    "FISCAL IMPACT:\nState budget account, cost estimate, or 'None'.\n\n"
                    "RECOMMENDATION:\nStaff recommends that the City Council approve {{title}}.",
                    True,
                ),
            ]
            for name, kind, desc, body_tpl, is_sys in extra_doc_templates:
                if not conn.execute("SELECT 1 FROM document_templates WHERE name = %s", (name,)).fetchone():
                    conn.execute(
                        "INSERT INTO document_templates (name, doc_kind, description, body_template, is_system) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (name, kind, desc, body_tpl, is_sys),
                    )
    if needs_pdf_backfill:
        t_slug = tenancy.get_current_tenant_slug()
        t_schema = get_current_tenant_schema()

        def _backfill_in_tenant() -> None:
            with tenant_context(t_slug, t_schema):
                _backfill_uploaded_pdf_text()

        _BACKFILL_EXECUTOR.submit(_backfill_in_tenant)


from concurrent.futures import ThreadPoolExecutor  # noqa: E402

_BACKFILL_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="agenda-backfill")
