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
from ... import migrations
from ...db import pool
from ...locks import AdvisoryLock

SCHEMA = """
CREATE TABLE IF NOT EXISTS repository_documents (
    id                  BIGSERIAL PRIMARY KEY,
    doc_number          TEXT NOT NULL DEFAULT '',
    category            TEXT NOT NULL DEFAULT 'Resolution',
    title               TEXT NOT NULL,
    counterparty        TEXT NOT NULL DEFAULT '',
    effective_date      TEXT NOT NULL DEFAULT '',
    expiration_date     TEXT NOT NULL DEFAULT '',
    renewal_notice_days INTEGER NOT NULL DEFAULT 30,
    status              TEXT NOT NULL DEFAULT 'active',
    tags                TEXT NOT NULL DEFAULT '',
    notes               TEXT NOT NULL DEFAULT '',
    is_public           BOOLEAN NOT NULL DEFAULT FALSE,
    auto_unpublish_on_expire BOOLEAN NOT NULL DEFAULT FALSE,
    created_by          TEXT NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE repository_documents ADD COLUMN IF NOT EXISTS auto_unpublish_on_expire BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS repo_docs_cat_idx ON repository_documents(category, status, id DESC);
CREATE TABLE IF NOT EXISTS repository_files (
    id           BIGSERIAL PRIMARY KEY,
    document_id  BIGINT NOT NULL REFERENCES repository_documents(id) ON DELETE CASCADE,
    title        TEXT NOT NULL DEFAULT '',
    filename     TEXT NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes   BIGINT NOT NULL DEFAULT 0,
    sha256       TEXT NOT NULL DEFAULT '',
    object_key   TEXT NOT NULL,
    uploaded_by  TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS repo_files_doc_idx ON repository_files(document_id, id);
CREATE TABLE IF NOT EXISTS public_records_requests (
    id              BIGSERIAL PRIMARY KEY,
    request_number  TEXT NOT NULL UNIQUE,
    requester_name  TEXT NOT NULL,
    requester_email TEXT NOT NULL DEFAULT '',
    requester_phone TEXT NOT NULL DEFAULT '',
    subject         TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    department      TEXT NOT NULL DEFAULT 'City Clerk',
    status          TEXT NOT NULL DEFAULT 'submitted',
    due_date        TEXT NOT NULL DEFAULT '',
    assigned_to     TEXT NOT NULL DEFAULT '',
    fee_estimate    TEXT NOT NULL DEFAULT '',
    response_notes  TEXT NOT NULL DEFAULT '',
    fulfillment_object_key TEXT NOT NULL DEFAULT '',
    fulfillment_filename   TEXT NOT NULL DEFAULT '',
    fulfilled_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE public_records_requests ADD COLUMN IF NOT EXISTS fulfillment_object_key TEXT NOT NULL DEFAULT '';
ALTER TABLE public_records_requests ADD COLUMN IF NOT EXISTS fulfillment_filename TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS prr_status_idx ON public_records_requests(status, id DESC);
"""

TABLES = """
CREATE TABLE repository_documents (
    id                       BIGSERIAL PRIMARY KEY,
    doc_number               TEXT NOT NULL DEFAULT '',
    category                 TEXT NOT NULL DEFAULT 'Resolution',
    title                    TEXT NOT NULL,
    counterparty             TEXT NOT NULL DEFAULT '',
    effective_date           TEXT NOT NULL DEFAULT '',
    expiration_date          TEXT NOT NULL DEFAULT '',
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

CREATE TABLE repository_files (
    id           BIGSERIAL PRIMARY KEY,
    document_id  BIGINT NOT NULL REFERENCES repository_documents(id) ON DELETE CASCADE,
    title        TEXT NOT NULL DEFAULT '',
    filename     TEXT NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes   BIGINT NOT NULL DEFAULT 0,
    sha256       TEXT NOT NULL DEFAULT '',
    object_key   TEXT NOT NULL,
    uploaded_by  TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX repo_files_doc_idx ON repository_files (document_id, id);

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
    due_date               TEXT NOT NULL DEFAULT '',
    assigned_to            TEXT NOT NULL DEFAULT '',
    fee_estimate           TEXT NOT NULL DEFAULT '',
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


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.RECORDS_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)
