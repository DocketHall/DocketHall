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

"""A backup holds every table and column of a city, read from a real database."""
import pytest

from tests.support.payments import sql

# Tables that a backup leaves out.
LEFT_OUT = {
    "core_help_feedback",
    "sessions",
    "personal_access_tokens",
    "password_reset_tokens",
    "email_verification_tokens",
    "subscription_confirm_tokens",
    "revoked_platform_tokens",
    "ai_consumed_confirm_tokens",
    "oidc_states",
    "platform_tenants",
    "rate_limit_hits",
    "server_migrations",
    "login_lockout_state",
    # Waiting mail and webhooks: restoring them would send old messages again.
    "core_outbox",
    # Packets waiting to be made: a missing one is made when somebody opens it.
    "agenda_packet_queue",
    # Sizes of agenda PDFs: a missing one is noted again when somebody opens the PDF.
    "agenda_pdf_sizes",
    # Scans waiting to be read: one that still waited is then found by its meeting and not by its words.
    "agenda_scan_queue",
    # The words of attachments: they are read again after a restore.
    "agenda_document_texts",
}


@pytest.fixture()
def stored(admin_client) -> dict[str, dict]:
    """The columns of each table, with whether its ID counts up by itself. The database fills in a generated column."""
    return sql("""
        SELECT json_object_agg(name, found) FROM (
            SELECT table_name AS name, json_build_object(
                'columns', json_agg(column_name ORDER BY column_name) FILTER (WHERE is_generated = 'NEVER'),
                'serial', bool_or(column_name = 'id' AND column_default LIKE 'nextval(%%')
            ) AS found
            FROM information_schema.columns JOIN information_schema.tables USING (table_schema, table_name)
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE' GROUP BY table_name
        ) t""")[0]


def test_a_backup_holds_every_table_and_column(stored):
    from app.backup.tables import get_export_tables

    exported = get_export_tables()
    names = [table[0] for table in exported]
    assert len(names) == len(set(names)) and len(names) > 90
    assert {name: sorted(columns) for name, columns, _, _ in exported} == {
        name: table["columns"] for name, table in stored.items() if name not in LEFT_OUT}


def test_a_backup_knows_which_ids_count_up(stored):
    """A restore sets the counter of each, so that the next new row gets an ID that is free."""
    from app.backup.tables import get_export_tables

    assert {name: serial for name, _, _, serial in get_export_tables()} == {
        name: table["serial"] for name, table in stored.items() if name not in LEFT_OUT}


def test_what_is_left_out_still_exists(stored):
    assert stored.keys() >= LEFT_OUT
