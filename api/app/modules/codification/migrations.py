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

"""Changes to the tables of the city code since they were first made."""
from ...migrations import Migration
from ...pdf_accessibility import exemptions
from ...rows import Conn
from ...unique_names import one_of_each
from .stored_pdfs import REPEALED_TITLE

def _withdraw_when_current_again(conn: Conn) -> None:
    """A section whose title no longer says it is repealed is current law, and so is not exempt."""
    conn.execute(exemptions.WITHDRAW_FUNCTION)
    conn.execute(
        "CREATE TRIGGER code_sections_no_longer_repealed AFTER UPDATE OF title ON code_sections "
        f"FOR EACH ROW WHEN (NEW.title !~* '{REPEALED_TITLE}') EXECUTE FUNCTION pdf_withdraw_exemption('codification')"
    )

def _withdraw_from_current_code(conn: Conn) -> None:
    """Earlier versions let staff exempt the PDF of a current section."""
    rows = conn.execute("SELECT id FROM code_sections WHERE title !~* %s", (REPEALED_TITLE,)).fetchall()
    exemptions.withdraw(conn, "codification", [row["id"] for row in rows])

def _one_code_number_of_each(conn: Conn) -> None:
    """A PDF import already takes 5-1a and 5-1A for the same section."""
    one_of_each(conn, "code_chapters", "code_prefix")
    one_of_each(conn, "code_sections", "section_number", within="chapter_id")


MIGRATIONS = (
    # When the file there now was stored (pdf_accessibility/exemptions.py). A file uploaded before this was recorded
    # was stored no later than the last change to its section.
    Migration("0001", "when_files_were_stored", """
        ALTER TABLE code_sections ADD COLUMN file_stored_at TIMESTAMPTZ;
        UPDATE code_sections SET file_stored_at = updated_at WHERE object_key <> '';
        CREATE FUNCTION code_sections_file_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.file_stored_at := now();
            RETURN NEW;
        END $$;
        CREATE TRIGGER code_sections_file_stored_at BEFORE UPDATE OF object_key ON code_sections
            FOR EACH ROW WHEN (NEW.object_key IS DISTINCT FROM OLD.object_key) EXECUTE FUNCTION code_sections_file_stored_at();
    """),
    Migration("0002", "withdraw_exemption_when_current", _withdraw_when_current_again),
    Migration("0003", "current_code_is_not_exempt", _withdraw_from_current_code, repeat_on_restore=True),
    # For the public search. PostgreSQL works it out again whenever the title or the text changes. Whether the section is
    # public is for each query to check. An index of a text with too many different words does not fit in a row; such a
    # text can still be saved, and is found by its start.
    Migration("0004", "public_search", """
        CREATE FUNCTION code_search_words(words TEXT) RETURNS tsvector LANGUAGE plpgsql IMMUTABLE AS $$
        BEGIN
            RETURN to_tsvector('english'::regconfig, words);
        EXCEPTION WHEN program_limit_exceeded THEN
            RETURN to_tsvector('english'::regconfig, left(words, 100000));
        END $$;
        ALTER TABLE code_sections ADD COLUMN public_search tsvector GENERATED ALWAYS AS (
            code_search_words(title || ' ' || body)
        ) STORED;
        CREATE INDEX code_sections_public_search_idx ON code_sections USING GIN (public_search);
    """),
    Migration("0005", "one_code_number_of_each", _one_code_number_of_each),
)
