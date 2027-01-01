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
from ...migrations import Migration

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version="0001",
        name="agenda_document_accessibility_ok",
        up="""
        ALTER TABLE agenda_documents ADD COLUMN IF NOT EXISTS accessibility_ok BOOLEAN;
        CREATE OR REPLACE FUNCTION agenda_documents_file_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.file_stored_at := now();
            NEW.accessibility_ok := NULL;
            RETURN NEW;
        END $$;
        """,
    ),
    Migration(
        version="0002",
        name="cancelled_meetings_and_late_items",
        up="""
        ALTER TABLE agendas ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMPTZ;
        ALTER TABLE agenda_items ADD COLUMN IF NOT EXISTS added_late_at TIMESTAMPTZ;
        """,
    ),
    Migration(
        version="0003",
        name="document_template_kinds",
        up="""
        ALTER TABLE document_templates ADD CONSTRAINT document_templates_doc_kind_allowed CHECK (doc_kind IN ('resolution', 'ordinance', 'proclamation', 'memo'));
        """,
    ),
)
