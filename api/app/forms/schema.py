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

"""The tables for forms and polls, and the examples a demo site starts with."""
import json
from typing import Any

from .. import form_queries as queries, migrations
from ..auth.config import is_demo_mode
from ..db import pool
from ..locks import AdvisoryLock

SCHEMA = """
CREATE TABLE IF NOT EXISTS city_forms (
    id                BIGSERIAL PRIMARY KEY,
    slug              TEXT NOT NULL UNIQUE,
    title             TEXT NOT NULL,
    form_kind         TEXT NOT NULL DEFAULT 'form',
    description       TEXT NOT NULL DEFAULT '',
    fields            JSONB NOT NULL DEFAULT '[]'::jsonb,
    allow_anonymous   BOOLEAN NOT NULL DEFAULT TRUE,
    show_poll_results BOOLEAN NOT NULL DEFAULT TRUE,
    closes_at         DATE,
    forward_emails    TEXT NOT NULL DEFAULT '',
    is_public         BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order        INTEGER NOT NULL DEFAULT 0,
    created_by        TEXT NOT NULL DEFAULT '',
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE city_forms ADD COLUMN IF NOT EXISTS forward_emails TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS city_form_submissions (
    id              BIGSERIAL PRIMARY KEY,
    form_id         BIGINT NOT NULL REFERENCES city_forms(id) ON DELETE CASCADE,
    submitter_name  TEXT NOT NULL DEFAULT '',
    submitter_email TEXT NOT NULL DEFAULT '',
    responses       JSONB NOT NULL DEFAULT '{}'::jsonb,
    status          TEXT NOT NULL DEFAULT 'new',
    staff_notes     TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE city_form_submissions ADD COLUMN IF NOT EXISTS voter_user_key TEXT NOT NULL DEFAULT '';
ALTER TABLE city_form_submissions ADD COLUMN IF NOT EXISTS voter_email_key TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS city_form_subs_form_idx ON city_form_submissions(form_id, id DESC);
"""

TABLES = """
CREATE TABLE city_forms (
    id                BIGSERIAL PRIMARY KEY,
    slug              TEXT NOT NULL UNIQUE,
    title             TEXT NOT NULL,
    form_kind         TEXT NOT NULL DEFAULT 'form'
        CONSTRAINT city_forms_form_kind_allowed CHECK (form_kind IN ('form', 'poll')),
    description       TEXT NOT NULL DEFAULT '',
    fields            JSONB NOT NULL DEFAULT '[]'::jsonb,
    allow_anonymous   BOOLEAN NOT NULL DEFAULT TRUE,
    show_poll_results BOOLEAN NOT NULL DEFAULT TRUE,
    closes_at         DATE,
    forward_emails    TEXT NOT NULL DEFAULT '',
    is_public         BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order        INTEGER NOT NULL DEFAULT 0,
    created_by        TEXT NOT NULL DEFAULT '',
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE city_form_submissions (
    id              BIGSERIAL PRIMARY KEY,
    form_id         BIGINT NOT NULL REFERENCES city_forms(id) ON DELETE CASCADE,
    submitter_name  TEXT NOT NULL DEFAULT '',
    submitter_email TEXT NOT NULL DEFAULT '',
    responses       JSONB NOT NULL DEFAULT '{}'::jsonb,
    status          TEXT NOT NULL DEFAULT 'new'
        CONSTRAINT city_form_submissions_status_allowed CHECK (status IN ('new', 'reviewed', 'archived')),
    staff_notes     TEXT NOT NULL DEFAULT '',
    voter_user_key  TEXT NOT NULL DEFAULT '',
    voter_email_key TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX city_form_subs_form_idx ON city_form_submissions (form_id, id DESC);
"""

_SEED_FORMS: list[dict[str, Any]] = [
    {
        "slug": "commission-application",
        "title": "Board, Commission & Volunteer Application",
        "form_kind": "form",
        "description": "Apply to serve on a city board, advisory commission, or volunteer committee.",
        "sort_order": 1,
        "fields": [
            {
                "key": "board_choice",
                "section": "Application Details",
                "label": "Which board, commission, or role are you applying for?",
                "type": "select",
                "required": True,
                "options": [
                    "Planning Commission",
                    "Parks & Trails Committee",
                    "Finance & Budget Advisory",
                    "Election Judge / Volunteer",
                    "Other / General Volunteer",
                ],
            },
            {
                "key": "qualifications",
                "section": "Application Details",
                "label": "Background, skills, or reason for interest",
                "type": "textarea",
                "required": True,
            },
            {
                "key": "prior_experience",
                "section": "Application Details",
                "label": "Have you previously served on a city board or community committee?",
                "type": "yes_no_explain",
                "required": False,
            },
        ],
    },
    {
        "slug": "house-watch",
        "title": "Vacation / House Watch Request",
        "form_kind": "form",
        "description": "Notify city staff or public safety when your residence will be unoccupied.",
        "sort_order": 2,
        "fields": [
            {
                "key": "property_address",
                "section": "Residence & Dates",
                "label": "Property Address",
                "type": "text",
                "required": True,
            },
            {
                "key": "departure_date",
                "section": "Residence & Dates",
                "label": "Departure Date",
                "type": "date",
                "required": True,
            },
            {
                "key": "return_date",
                "section": "Residence & Dates",
                "label": "Return Date",
                "type": "date",
                "required": True,
            },
            {
                "key": "emergency_contact",
                "section": "Emergency & Property Notes",
                "label": "Local emergency contact (name & phone)",
                "type": "text",
                "required": True,
            },
            {
                "key": "vehicles_notes",
                "section": "Emergency & Property Notes",
                "label": "Vehicles in driveway, lights on timers, or keyholder notes",
                "type": "textarea",
                "required": False,
            },
        ],
    },
    {
        "slug": "data-request",
        "title": "Public Data / Records Request",
        "form_kind": "form",
        "description": "Submit a formal request for municipal public records or government data.",
        "sort_order": 3,
        "fields": [
            {
                "key": "records_requested",
                "section": "Request Details",
                "label": "Describe the records or data you are requesting",
                "type": "textarea",
                "required": True,
            },
            {
                "key": "delivery_format",
                "section": "Request Details",
                "label": "Preferred delivery method",
                "type": "radio",
                "required": True,
                "options": [
                    "Electronic / PDF via Email",
                    "In-Person Inspection at City Hall",
                    "Paper Copies (standard copy fees may apply)",
                ],
            },
        ],
    },
    {
        "slug": "park-priorities-poll",
        "title": "Community Poll: 2026 Park & Trail Priorities",
        "form_kind": "poll",
        "description": "Share your top priority for city park and trail investments this year.",
        "sort_order": 4,
        "fields": [
            {
                "key": "top_priority",
                "section": "Cast Your Vote",
                "label": "Which park or trail improvement should the city prioritize first?",
                "type": "radio",
                "required": True,
                "options": [
                    "Playground Equipment Upgrades",
                    "Trail Repaving & Lighting",
                    "Beach / Lakefront Improvements",
                    "Dog Park / Open Space",
                ],
            },
            {
                "key": "comments",
                "section": "Cast Your Vote",
                "label": "Additional comments (optional)",
                "type": "textarea",
                "required": False,
            },
        ],
    },
]


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.FORMS_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)
        existing = queries.count_forms(conn)
        if is_demo_mode() and existing == 0:
            for item in _SEED_FORMS:
                queries.insert_example(conn, {**item, "fields": json.dumps(item["fields"]), "created_by": "system"})
