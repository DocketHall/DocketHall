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

"""Changes to the agenda tables of cities that already exist. The numbers go on after those folded into ``TABLES``."""
from ...schema_changes.migration import Migration

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        "0004",
        "several_motions_on_an_item",
        """
ALTER TABLE agenda_items ADD COLUMN minutes_vote_needed TEXT NOT NULL DEFAULT ''
    CONSTRAINT agenda_items_minutes_vote_needed_allowed CHECK (minutes_vote_needed IN (
        '', 'two_thirds_voting', 'majority_members', 'two_thirds_members', 'three_fourths_members', 'four_fifths_members'
    ));
CREATE TABLE agenda_item_motions (
    id                  BIGSERIAL PRIMARY KEY,
    agenda_item_id      BIGINT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
    position            INTEGER NOT NULL,
    motion              TEXT NOT NULL,
    minutes_action      TEXT NOT NULL DEFAULT '',
    minutes_motion_by   TEXT NOT NULL DEFAULT '',
    minutes_second_by   TEXT NOT NULL DEFAULT '',
    minutes_vote        TEXT NOT NULL DEFAULT '',
    minutes_roll_call   JSONB NOT NULL DEFAULT '[]'::jsonb,
    minutes_vote_needed TEXT NOT NULL DEFAULT ''
        CONSTRAINT agenda_item_motions_minutes_vote_needed_allowed CHECK (minutes_vote_needed IN (
        '', 'two_thirds_voting', 'majority_members', 'two_thirds_members', 'three_fourths_members', 'four_fifths_members'
    )),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_item_motions_item_idx ON agenda_item_motions (agenda_item_id, position);
""",
    ),
    Migration(
        "0005",
        "ordinances",
        """
CREATE TABLE agenda_ordinances (
    id                  BIGSERIAL PRIMARY KEY,
    number              TEXT NOT NULL,
    title               TEXT NOT NULL,
    code_section        TEXT NOT NULL DEFAULT '',
    summary             TEXT NOT NULL DEFAULT '',
    first_reading_on    DATE,
    hearing_on          DATE,
    hearing_notice_on   DATE,
    hearing_proof_on    DATE,
    adopted_on          DATE,
    publish_as          TEXT NOT NULL DEFAULT 'full'
        CONSTRAINT agenda_ordinances_publish_as_allowed CHECK (publish_as IN ('full', 'summary')),
    summary_approved_on DATE,
    published_on        DATE,
    publication_proof_on DATE,
    code_updated_on     DATE,
    outcome             TEXT NOT NULL DEFAULT ''
        CONSTRAINT agenda_ordinances_outcome_allowed CHECK (outcome IN ('', 'withdrawn', 'not_adopted')),
    notes               TEXT NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX agenda_ordinances_number_idx ON agenda_ordinances (LOWER(number));
ALTER TABLE agenda_preferences ADD COLUMN official_newspaper TEXT NOT NULL DEFAULT '';
ALTER TABLE agenda_preferences ADD COLUMN hearing_notice_days INTEGER NOT NULL DEFAULT 10;
ALTER TABLE agenda_preferences ADD COLUMN ordinance_notice_closing TEXT NOT NULL DEFAULT '';
""",
    ),
    Migration(
        "0006",
        "scan_reading_queue",
        """
CREATE TABLE agenda_scan_queue (
    agenda_id       BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CONSTRAINT agenda_scan_queue_kind_allowed CHECK (kind IN ('packet', 'minutes')),
    object_key      TEXT NOT NULL,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (agenda_id, kind)
);
""",
    ),
    Migration(
        "0007",
        "scans_read_in_parts",
        """
-- The pages that are still to be read, counted from 1. Empty until the first part was read.
ALTER TABLE agenda_scan_queue ADD COLUMN pages_left INTEGER[] NOT NULL DEFAULT '{}';
""",
    ),
    Migration(
        "0008",
        "text_of_attachments",
        """
-- The words of the PDFs attached to agenda items, so that a search finds them. Filled in by document_texts.py.
CREATE TABLE agenda_document_texts (
    document_id     BIGINT PRIMARY KEY REFERENCES agenda_documents(id) ON DELETE CASCADE,
    object_key      TEXT NOT NULL,
    text            TEXT NOT NULL DEFAULT '',
    pages_left      INTEGER[] NOT NULL DEFAULT '{}',
    attempts        INTEGER NOT NULL DEFAULT 0,
    -- NULL once the file was read or given up on.
    next_attempt_at TIMESTAMPTZ,
    search          tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
);
CREATE INDEX agenda_document_texts_search_idx ON agenda_document_texts USING GIN (search);
""",
    ),
    Migration(
        "0009",
        "when_ordinances_take_effect",
        """
-- Empty when the ordinance names no day of its own.
ALTER TABLE agenda_ordinances ADD COLUMN effective_on DATE;
-- How soon after an adoption the city code is brought up to date. 0: the city has no such rule.
ALTER TABLE agenda_preferences ADD COLUMN code_update_days INTEGER NOT NULL DEFAULT 0;
""",
    ),
    Migration(
        "0010",
        "follow_ups_shown_to_the_council",
        """
-- A to-do that came from an agenda item, and that staff chose to show beside what was decided on that item.
ALTER TABLE agenda_items ADD COLUMN council_sees BOOLEAN NOT NULL DEFAULT FALSE;
""",
    ),
    Migration(
        "0011",
        "private_notes_on_a_packet",
        """
-- What one person wrote for themselves about a meeting, or about one item of it. The note of an item moves with the item.
CREATE TABLE agenda_member_notes (
    id             BIGSERIAL PRIMARY KEY,
    user_id        BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    agenda_id      BIGINT REFERENCES agendas(id) ON DELETE CASCADE,
    agenda_item_id BIGINT REFERENCES agenda_items(id) ON DELETE CASCADE,
    note           TEXT NOT NULL DEFAULT '',
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT agenda_member_notes_about_one CHECK (num_nonnulls(agenda_id, agenda_item_id) = 1),
    CONSTRAINT agenda_member_notes_one_each UNIQUE NULLS NOT DISTINCT (user_id, agenda_id, agenda_item_id)
);
CREATE INDEX agenda_member_notes_agenda_idx ON agenda_member_notes (agenda_id);
CREATE INDEX agenda_member_notes_item_idx ON agenda_member_notes (agenda_item_id);
""",
    ),
    Migration(
        "0012",
        "editors_of_one_board",
        """
-- Whose agendas somebody manages who has the permission for their own boards only. The name is as in agendas.body.
CREATE TABLE agenda_board_editors (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body    TEXT NOT NULL,
    PRIMARY KEY (user_id, body)
);
""",
    ),
)
