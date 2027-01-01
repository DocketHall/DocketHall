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

"""Tables for contracts, resolutions and other documents, and for requests for public records."""

TABLES = """
CREATE TABLE repository_documents (
    id                       BIGSERIAL PRIMARY KEY,
    doc_number               TEXT NOT NULL DEFAULT '',
    category                 TEXT NOT NULL DEFAULT 'Resolution',
    title                    TEXT NOT NULL,
    counterparty             TEXT NOT NULL DEFAULT '',
    effective_date           DATE,
    expiration_date          DATE,
    renewal_notice_days      INTEGER NOT NULL DEFAULT 30,
    status                   TEXT NOT NULL DEFAULT 'active'
        CONSTRAINT repository_documents_status_allowed CHECK (status IN (
            'active', 'pending', 'expired', 'archived', 'superseded'
        )),
    tags                     TEXT NOT NULL DEFAULT '',
    notes                    TEXT NOT NULL DEFAULT '',
    is_public                BOOLEAN NOT NULL DEFAULT FALSE,
    auto_unpublish_on_expire BOOLEAN NOT NULL DEFAULT FALSE,
    created_by               TEXT NOT NULL DEFAULT '',
    created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX repo_docs_cat_idx ON repository_documents (category, status, id DESC);
CREATE UNIQUE INDEX repository_documents_doc_number_any_case_uniq ON repository_documents (LOWER(doc_number)) WHERE doc_number <> '';

CREATE TABLE repository_files (
    id             BIGSERIAL PRIMARY KEY,
    document_id    BIGINT NOT NULL REFERENCES repository_documents(id) ON DELETE CASCADE,
    title          TEXT NOT NULL DEFAULT '',
    filename       TEXT NOT NULL,
    content_type   TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes     BIGINT NOT NULL DEFAULT 0,
    sha256         TEXT NOT NULL DEFAULT '',
    object_key     TEXT NOT NULL,
    uploaded_by    TEXT NOT NULL DEFAULT '',
    file_stored_at TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX repo_files_doc_idx ON repository_files (document_id, id);
CREATE FUNCTION repository_files_file_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.file_stored_at := now();
    RETURN NEW;
END $$;
CREATE TRIGGER repository_files_file_stored_at BEFORE UPDATE OF object_key ON repository_files
    FOR EACH ROW WHEN (NEW.object_key IS DISTINCT FROM OLD.object_key) EXECUTE FUNCTION repository_files_file_stored_at();

CREATE TABLE public_records_requests (
    id                     BIGSERIAL PRIMARY KEY,
    request_number         TEXT NOT NULL UNIQUE,
    requester_name         TEXT NOT NULL,
    requester_email        TEXT NOT NULL DEFAULT '',
    requester_phone        TEXT NOT NULL DEFAULT '',
    subject                TEXT NOT NULL,
    description            TEXT NOT NULL DEFAULT '',
    department             TEXT NOT NULL DEFAULT 'City Clerk',
    status                 TEXT NOT NULL DEFAULT 'submitted'
        CONSTRAINT public_records_requests_status_allowed CHECK (status IN (
            'submitted', 'in_review', 'ready', 'fulfilled', 'denied'
        )),
    due_date               DATE,
    assigned_to            TEXT NOT NULL DEFAULT '',
    fee_estimate_cents     BIGINT
        CONSTRAINT public_records_requests_fee_estimate_cents_check CHECK (fee_estimate_cents >= 0),
    response_notes         TEXT NOT NULL DEFAULT '',
    fulfillment_object_key TEXT NOT NULL DEFAULT '',
    fulfillment_filename   TEXT NOT NULL DEFAULT '',
    fulfilled_at           TIMESTAMPTZ,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX prr_status_idx ON public_records_requests (status, id DESC);
-- Numbers are looked up ignoring case.
CREATE INDEX public_records_requests_number_upper_idx ON public_records_requests (UPPER(request_number));
CREATE INDEX public_records_requests_email_idx ON public_records_requests (LOWER(requester_email));
"""
