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

"""Notice tables."""

TABLES = """
CREATE TABLE city_notices (
    id                   BIGSERIAL PRIMARY KEY,
    title                TEXT NOT NULL,
    category             TEXT NOT NULL DEFAULT 'news'
        CONSTRAINT city_notices_category_allowed CHECK (category IN ('news', 'public_notice', 'bid', 'job')),
    summary              TEXT NOT NULL DEFAULT '',
    body                 TEXT NOT NULL DEFAULT '',
    department           TEXT NOT NULL DEFAULT '',
    contact_info         TEXT NOT NULL DEFAULT '',
    attachment_url       TEXT NOT NULL DEFAULT '',
    attachment_key        TEXT NOT NULL DEFAULT '',
    attachment_filename   TEXT NOT NULL DEFAULT '',
    attachment_size_bytes BIGINT NOT NULL DEFAULT 0,
    attachment_stored_at  TIMESTAMPTZ,
    publish_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    scheduled_publish_at  TIMESTAMPTZ,
    expires_at            DATE,
    deadline_at           DATE,
    is_pinned             BOOLEAN NOT NULL DEFAULT FALSE,
    is_published          BOOLEAN NOT NULL DEFAULT TRUE,
    notify_subscribers    BOOLEAN NOT NULL DEFAULT FALSE,
    created_by            TEXT NOT NULL DEFAULT '',
    attachment_alt        TEXT NOT NULL DEFAULT '',
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX city_notices_cat_idx ON city_notices (category, is_published, publish_at DESC);
CREATE FUNCTION city_notices_attachment_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.attachment_stored_at := now();
    RETURN NEW;
END $$;
CREATE TRIGGER city_notices_attachment_stored_at BEFORE UPDATE OF attachment_key ON city_notices
    FOR EACH ROW WHEN (NEW.attachment_key IS DISTINCT FROM OLD.attachment_key) EXECUTE FUNCTION city_notices_attachment_stored_at();

CREATE TABLE city_notice_responses (
    id              BIGSERIAL PRIMARY KEY,
    notice_id       BIGINT NOT NULL REFERENCES city_notices(id) ON DELETE CASCADE,
    response_type   TEXT NOT NULL DEFAULT 'job_application'
        CONSTRAINT city_notice_responses_response_type_allowed CHECK (response_type IN ('job_application', 'bid_planholder')),
    applicant_name  TEXT NOT NULL,
    applicant_email TEXT NOT NULL DEFAULT '',
    applicant_phone TEXT NOT NULL DEFAULT '',
    organization    TEXT NOT NULL DEFAULT '',
    cover_note      TEXT NOT NULL DEFAULT '',
    client_key      TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX city_notice_responses_idx ON city_notice_responses (notice_id, id DESC);
"""
