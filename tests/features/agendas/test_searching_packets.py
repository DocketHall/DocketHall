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

"""The public search finds words in uploaded packets and approved minutes."""

import pytest

from tests.support.agendas import HELD, finalize, make_agenda, patch_agenda
from tests.support.payments import ok, sql


@pytest.fixture()
def agenda(admin_client):
    number = make_agenda(admin_client, title="March")["id"]
    sql("UPDATE agendas SET uploaded_packet_text = 'The culvert on Elm was replaced', "
        "uploaded_minutes_text = 'A zeppelin was discussed' WHERE id = %s", number)
    return number


def _found(client, words):
    return [r["id"] for r in ok(client.get("/api/public/search", params={"q": words}))["results"] if r["module_id"] == "agendas"]


def test_packets_are_found_once_the_agenda_is_published(admin_client, anon_client, agenda):
    assert _found(anon_client, "culvert") == []
    finalize(admin_client, agenda)
    for words in ("culvert", "culv", "culvert elm", "march culvert", "CULVERTS"):
        assert _found(anon_client, words) == [agenda], words
    assert _found(anon_client, "culvert bridge") == []


def test_minutes_are_found_only_while_they_are_approved(admin_client, anon_client, agenda):
    finalize(admin_client, agenda)
    assert _found(anon_client, "zeppelin") == []
    patch_agenda(admin_client, agenda, meeting_date=HELD, minutes_status="approved")
    assert _found(anon_client, "zeppelin") == [agenda]
    sql("UPDATE agendas SET minutes_status = 'draft' WHERE id = %s", agenda)
    assert _found(anon_client, "zeppelin") == []


@pytest.mark.parametrize("words", ["&", "a", "the", "o'neil", "2026-14", "_ _", "!!", "elm:*", "'", "\\", "x" * 200])
def test_any_text_can_be_searched_for(anon_client, words):
    ok(anon_client.get("/api/public/search", params={"q": words}))


@pytest.mark.parametrize("published_only", [True, False])
def test_the_text_is_searched_with_an_index(agenda, published_only):
    from app.db import pool
    from app.modules.agendas.text_search import text_matches

    with pool.connection() as conn, conn.transaction(force_rollback=True):
        # Among few agendas, reading them all is as quick as using the index.
        conn.execute("INSERT INTO agendas (title, uploaded_packet_text) SELECT 'Meeting ' || n, repeat('budget ', 200) FROM generate_series(1, 3000) n")
        conn.execute("ANALYZE agendas")
        plan = conn.execute(
            f"EXPLAIN SELECT 1 FROM agendas a WHERE {text_matches(published_only=published_only)}",
            {"query": "culvert", "starts": "culvert:*"},
        ).fetchall()
    index = "agendas_public_search_idx" if published_only else "agendas_pdf_fts_idx"
    assert any(index in row["QUERY PLAN"] for row in plan), plan


def test_a_restored_backup_can_be_searched(admin_client, anon_client, agenda):
    from tests.support.backup import download_archive, restore

    finalize(admin_client, agenda)
    archive = download_archive(admin_client)
    sql("DELETE FROM agendas")
    ok(restore(admin_client, archive))
    assert _found(anon_client, "culvert") == [agenda]
