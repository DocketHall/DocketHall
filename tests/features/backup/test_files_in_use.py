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

"""Cleanup deletes files nothing refers to, so the search for references may never miss one quietly."""

from contextlib import nullcontext

import pytest
from psycopg.errors import UndefinedColumn

from tests.support.backup import store
from tests.support.payments import uid


@pytest.fixture()
def scan(api_client, monkeypatch):
    """Runs the scan after this change to the tables, and undoes the change. Returns the file's status."""
    from app.backup import storage_admin
    from app.db import pool

    def run(change):
        key = store(f"notices/{uid()}.pdf", b"%PDF-")
        with pool.connection() as conn:
            monkeypatch.setattr(storage_admin, "pool", type("Pool", (), {"connection": lambda _self: nullcontext(conn)})())
            try:
                conn.execute("INSERT INTO pdf_original_versions (source_type, source_id, object_key, sha256, size_bytes) "
                             "VALUES ('notice', 1, %s, 'x', 5)", (key,))
                conn.execute(change)
                _, items = storage_admin._scan_storage(0)
                conn.execute("SELECT 1")  # the connection still works
            finally:
                conn.rollback()
        return next(i["status"] for i in items if i["key"] == key)

    return run


@pytest.mark.parametrize("table", ["permit_documents", "code_sections", "code_revisions", "core_integrations", "agendas"])
def test_a_feature_that_is_not_installed_does_not_stop_the_search(scan, table):
    assert scan(f"DROP TABLE {table} CASCADE") == "referenced"


@pytest.mark.parametrize(("table", "column"), [
    ("permit_documents", "object_key"), ("code_sections", "body"), ("code_revisions", "previous_body"), ("core_integrations", "config"),
])
def test_any_other_problem_stops_the_search(scan, table, column):
    with pytest.raises(UndefinedColumn):
        scan(f"ALTER TABLE {table} RENAME COLUMN {column} TO renamed")


def test_a_problem_with_the_list_of_agendas_stops_the_search(scan):
    """Without that list, the saved PDFs of finalized agendas would look unused."""
    with pytest.raises(ValueError):
        scan("ALTER TABLE agendas RENAME TO all_agendas; INSERT INTO all_agendas (title) VALUES ('Budget'); "
             "CREATE VIEW agendas AS SELECT 'x' AS id, uploaded_packet_key, uploaded_minutes_key FROM all_agendas")
