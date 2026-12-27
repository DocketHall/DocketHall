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

"""Changes to the module's tables since they were first released."""
from psycopg.types.json import Jsonb

from ...dates import long_date, saved_date
from ...migrations import Migration
from ...rows import Conn
from ...unique_names import Name, OneOfEach
from .schema import _DOCUMENT_TEMPLATES

# What the public may find: approved minutes only. PostgreSQL works it out again whenever a row changes, also when only
# the status of the minutes does. Whether the agenda itself is public is for each query to check.
_PUBLIC_SEARCH = """
ALTER TABLE agendas ADD COLUMN public_search tsvector GENERATED ALWAYS AS (
    to_tsvector(
        'english',
        title || ' ' || body || ' ' || uploaded_packet_text || ' ' ||
        CASE WHEN minutes_status = 'approved' THEN uploaded_minutes_text ELSE '' END
    )
) STORED;
CREATE INDEX agendas_public_search_idx ON agendas USING GIN (public_search);
"""

_ROLL_CALL = "CASE WHEN jsonb_typeof(i.minutes_roll_call) = 'array' THEN i.minutes_roll_call ELSE '[]'::jsonb END"


def _use_names_of_members(conn: Conn) -> None:
    """Put people's names where agendas recorded their sign-in names. Approved minutes stay as they were approved."""
    accounts = conn.execute(
        "SELECT username AS sign_in_name, trim(first_name || ' ' || last_name) AS name FROM users WHERE role = 'council_member' "
        "UNION SELECT s.submitted_username, trim(u.first_name || ' ' || u.last_name) "
        "FROM council_submissions s JOIN users u ON u.id = s.submitted_by WHERE s.submitted_username <> ''"
    ).fetchall()
    names = {r["sign_in_name"]: r["name"] for r in accounts if r["name"] and "@" not in r["name"]}
    if not names:
        return
    conn.execute(
        "UPDATE agenda_items i SET "
        "  presenter = COALESCE(%(names)s->>trim(i.presenter), i.presenter), "
        "  minutes_motion_by = COALESCE(%(names)s->>trim(i.minutes_motion_by), i.minutes_motion_by), "
        "  minutes_second_by = COALESCE(%(names)s->>trim(i.minutes_second_by), i.minutes_second_by), "
        "  minutes_roll_call = COALESCE(("
        "    SELECT jsonb_agg(CASE WHEN %(names)s ? trim(vote->>'member') "
        "      THEN vote || jsonb_build_object('member', %(names)s->>trim(vote->>'member')) ELSE vote END ORDER BY place) "
        f"    FROM jsonb_array_elements({_ROLL_CALL}) WITH ORDINALITY AS votes (vote, place)"
        "  ), '[]'::jsonb) "
        "WHERE NOT EXISTS (SELECT 1 FROM agendas a WHERE a.id = i.agenda_id AND a.minutes_status = 'approved') "
        "  AND (%(names)s ?| ARRAY[trim(i.presenter), trim(i.minutes_motion_by), trim(i.minutes_second_by)] "
        f"    OR EXISTS (SELECT 1 FROM jsonb_array_elements({_ROLL_CALL}) AS votes (vote) WHERE %(names)s ? trim(vote->>'member')))",
        {"names": Jsonb(names)},
    )


# The wording this replaces, so that a template the city has changed is left as the city wrote it.
_FIRST_WORDING = {
    "Standard Resolution": "cbaa661f3ba99c0d77b69870c15e1fe0",
    "Standard Ordinance": "a5d855d716c1e8f82f188ca51ac238ea",
    "Amending an Existing Ordinance": "b2043037bd95d9db335dc5cedea0e486",
    "Adopting a City Code": "e5f9cfed2244bc9a81d3c970d4e50434",
}


def _use_league_wording(conn: Conn) -> None:
    """Give the resolution and ordinance templates the app came with the League's models, unless someone changed them."""
    for name, _, _, body in _DOCUMENT_TEMPLATES:
        if name in _FIRST_WORDING:
            conn.execute(
                "UPDATE document_templates SET body_template = %s, updated_at = now() "
                "WHERE name = %s AND is_system AND md5(body_template) = %s",
                (body, name, _FIRST_WORDING[name]),
            )


def _write_folder_dates_in_words(conn: Conn) -> None:
    """A folder kept from a deleted meeting said (2027-03-05). Dates everywhere else, and in newer folders, are 5 Mar 2027."""
    rows = conn.execute("SELECT DISTINCT folder FROM agenda_items WHERE folder ~ '^From: .* \\(\\d{4}-\\d\\d-\\d\\d\\)$'").fetchall()
    for folder in (r["folder"] for r in rows):
        if day := saved_date(folder[-11:-1]):
            conn.execute("UPDATE agenda_items SET folder = %s WHERE folder = %s", (f"{folder[:-12]}({long_date(day)})", folder))


MIGRATIONS = (
    Migration(
        "0001", "comment_client_key",
        "ALTER TABLE agenda_public_comments ADD COLUMN client_key TEXT NOT NULL DEFAULT ''",
    ),
    Migration("0002", "public_search", _PUBLIC_SEARCH),
    Migration("0003", "names_of_members", _use_names_of_members, repeat_on_restore=True),
    Migration("0004", "pdf_sizes", """
        CREATE TABLE agenda_pdf_sizes (
            agenda_id  BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
            kind       TEXT NOT NULL,
            size_bytes BIGINT NOT NULL,
            PRIMARY KEY (agenda_id, kind)
        );
    """),
    Migration(
        "0005", "why_a_file_was_declined",
        "ALTER TABLE council_submission_documents ADD COLUMN review_note TEXT NOT NULL DEFAULT ''",
    ),
    # When the file there now was stored (pdf_accessibility/exemptions.py). A file uploaded before this was recorded
    # was stored no later than the last change to its meeting.
    Migration("0006", "when_files_were_stored", """
        ALTER TABLE agenda_documents ADD COLUMN file_stored_at TIMESTAMPTZ;
        CREATE FUNCTION agenda_documents_file_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.file_stored_at := now();
            RETURN NEW;
        END $$;
        CREATE TRIGGER agenda_documents_file_stored_at BEFORE UPDATE OF object_key ON agenda_documents
            FOR EACH ROW WHEN (NEW.object_key IS DISTINCT FROM OLD.object_key) EXECUTE FUNCTION agenda_documents_file_stored_at();

        ALTER TABLE agendas ADD COLUMN uploaded_packet_stored_at TIMESTAMPTZ;
        UPDATE agendas SET uploaded_packet_stored_at = updated_at WHERE uploaded_packet_key <> '';
        CREATE FUNCTION agendas_uploaded_packet_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.uploaded_packet_stored_at := now();
            RETURN NEW;
        END $$;
        CREATE TRIGGER agendas_uploaded_packet_stored_at BEFORE UPDATE OF uploaded_packet_key ON agendas
            FOR EACH ROW WHEN (NEW.uploaded_packet_key IS DISTINCT FROM OLD.uploaded_packet_key) EXECUTE FUNCTION agendas_uploaded_packet_stored_at();

        ALTER TABLE agendas ADD COLUMN uploaded_minutes_stored_at TIMESTAMPTZ;
        UPDATE agendas SET uploaded_minutes_stored_at = updated_at WHERE uploaded_minutes_key <> '';
        CREATE FUNCTION agendas_uploaded_minutes_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.uploaded_minutes_stored_at := now();
            RETURN NEW;
        END $$;
        CREATE TRIGGER agendas_uploaded_minutes_stored_at BEFORE UPDATE OF uploaded_minutes_key ON agendas
            FOR EACH ROW WHEN (NEW.uploaded_minutes_key IS DISTINCT FROM OLD.uploaded_minutes_key) EXECUTE FUNCTION agendas_uploaded_minutes_stored_at();
    """),
    Migration(
        "0007", "speaker_cancel_links",
        "ALTER TABLE agenda_speakers ADD COLUMN cancel_token_hash TEXT NOT NULL DEFAULT ''",
    ),
    Migration("0008", "league_model_documents", _use_league_wording, repeat_on_restore=True),
    # Two templates with one name cannot be told apart in the list.
    OneOfEach("0009", "one_template_of_each_name", names=(Name("agenda_templates", "name"), Name("document_templates", "name"))),
    Migration("0010", "folder_dates_in_words", _write_folder_dates_in_words, repeat_on_restore=True),
    Migration(
        "0011", "bodies_that_take_proposals",
        """ALTER TABLE agenda_preferences ADD COLUMN proposal_bodies JSONB NOT NULL DEFAULT '["City Council"]'::jsonb""",
    ),
    # Until then a body took proposals when "council" was in its name.
    Migration("0012", "councils_take_proposals", """
        UPDATE agenda_preferences SET proposal_bodies = COALESCE((
            SELECT jsonb_agg(name ORDER BY place) FROM jsonb_array_elements_text(bodies) WITH ORDINALITY AS b (name, place)
            WHERE STRPOS(LOWER(name), 'council') > 0
        ), '[]'::jsonb)
    """, repeat_on_restore=True),
)
