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

"""Changes to the tables of public records since they were first made."""
from ...migrations import Migration
from ...rows import Conn
from ...unique_names import one_of_each

def _one_record_number_of_each(conn: Conn) -> None:
    """A number names one record."""
    one_of_each(conn, "repository_documents", "doc_number")


MIGRATIONS = (
    # When the file there now was stored (pdf_accessibility/exemptions.py). Only a repair replaces one, so a file from
    # before this was recorded counts from when it was added.
    Migration("0001", "when_files_were_stored", """
        ALTER TABLE repository_files ADD COLUMN file_stored_at TIMESTAMPTZ;
        CREATE FUNCTION repository_files_file_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.file_stored_at := now();
            RETURN NEW;
        END $$;
        CREATE TRIGGER repository_files_file_stored_at BEFORE UPDATE OF object_key ON repository_files
            FOR EACH ROW WHEN (NEW.object_key IS DISTINCT FROM OLD.object_key) EXECUTE FUNCTION repository_files_file_stored_at();
    """),
    Migration("0002", "one_record_number_of_each", _one_record_number_of_each),
)
