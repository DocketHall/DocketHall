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


def _hit(client, words):
    [hit] = [r for r in ok(client.get("/api/public/search", params={"q": words}))["results"] if r["module_id"] == "agendas"]
    return hit


def test_a_hit_opens_the_page_that_has_all_the_words(admin_client, anon_client, agenda):
    sql("UPDATE agendas SET uploaded_packet_text = %s WHERE id = %s", "Elm Street\fThe bridge\fThe culvert on Elm\fculvert on Elm again", agenda)
    finalize(admin_client, agenda)
    hit = _hit(anon_client, "elm culv")
    assert (hit["file_url"], hit["file_name"]) == (f"/api/agendas/public/{agenda}/packet.pdf#page=3", "Packet, page 3")
    assert "culvert on Elm" in hit["subtitle"]
    apart = _hit(anon_client, "bridge street")  # on two pages
    assert apart["file_url"] is None


def test_a_text_without_page_breaks_names_no_page(admin_client, anon_client, agenda):
    finalize(admin_client, agenda)
    hit = _hit(anon_client, "culvert")
    assert (hit["file_url"], hit["file_name"]) == (f"/api/agendas/public/{agenda}/packet.pdf", "Packet")


@pytest.fixture()
def attached(admin_client):
    """An agenda with one attached PDF that was not read yet."""
    sql("DELETE FROM agenda_documents")
    agenda = make_agenda(admin_client, "Ditch work")
    item = agenda["items"][0]["id"]
    return agenda["id"], sql(
        "INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
        "VALUES (%s, 1, 'Bid', 'bid.pdf', 'application/pdf', 1, '', 'agendas/bid.pdf') RETURNING id", item)[0]


def _reads(monkeypatch, *answers):
    """Let each reading of an attachment give these pages, and the pages that it could not read."""
    from app.modules.agendas import document_texts
    from app.modules.agendas.scan_queue import PartRead

    asked, left = [], list(answers)

    def read(key, _max, pages):
        asked.append((key, pages))
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        text, unread, used_ocr = answer
        return PartRead(text, pages, unread, used_ocr)

    monkeypatch.setattr(document_texts, "read_part", read)
    return asked, document_texts.read_next_document


def test_an_attachment_is_read_and_found_by_residents_who_can_open_it(admin_client, anon_client, attached, monkeypatch):
    agenda, document = attached
    _, read_next = _reads(monkeypatch, (["Prices", "The excavator rate"], [], False))
    assert read_next() == 1 and read_next() == 0
    assert _found(anon_client, "excavator") == []
    # Not through the page: that builds the packet, and the attachment has no stored file here.
    sql("UPDATE agendas SET status = 'Finalized Agendas', finalized_at = now() WHERE id = %s", agenda)
    hit = _hit(anon_client, "excavator")
    assert (hit["file_url"], hit["file_name"]) == (f"/api/agendas/public/{agenda}/documents/{document}/file#page=2", "Bid, page 2")
    sql("UPDATE agendas SET uploaded_packet_key = 'agendas/whole.pdf' WHERE id = %s", agenda)
    assert _found(anon_client, "excavator") == []


def test_the_assistant_says_on_which_page_it_found_something(admin_client, attached, monkeypatch):
    from app.db import pool
    from app.modules.agendas import text_search

    agenda, document = attached
    _, read_next = _reads(monkeypatch, (["The excavator rate"], [], False))
    read_next()
    sql("UPDATE agendas SET uploaded_packet_key = 'x', uploaded_minutes_text = 'a\fexcavator' WHERE id = %s", agenda)
    with pool.connection() as conn:
        for published_only, files in ((False, ["minutes", "attachment"]), (True, [])):
            found = text_search.places_found(conn, [agenda], "excavator", published_only=published_only).get(agenda, [])
            assert [place["file"] for place in found] == files
        assert bool(text_search.search_agendas(conn, "excavator", ["excavator"], 5, published_only=False))


def test_a_long_scan_goes_on_and_a_replaced_file_starts_again(attached, monkeypatch):
    _, document = attached
    asked, read_next = _reads(
        monkeypatch, (["one", "", ""], [2, 3], True), (["", "two", ""], [3], True), (["new"], [], False),
    )
    read_next()
    read_next()
    assert sql("SELECT text, pages_left FROM agenda_document_texts WHERE document_id = %s", document) == ("one\ftwo", [3])
    sql("UPDATE agenda_documents SET object_key = 'agendas/other.pdf' WHERE id = %s", document)
    read_next()
    assert asked == [("agendas/bid.pdf", []), ("agendas/bid.pdf", [2, 3]), ("agendas/other.pdf", [])]
    assert sql("SELECT text, next_attempt_at FROM agenda_document_texts WHERE document_id = %s", document) == ("new", None)


@pytest.mark.parametrize("answer", [RuntimeError("damaged"), ([""], [1], False)])
def test_an_attachment_that_cannot_be_read_is_given_up_on(attached, monkeypatch, answer):
    from app.modules.agendas.scan_queue import MAX_ATTEMPTS

    asked, read_next = _reads(monkeypatch, *[answer] * (MAX_ATTEMPTS + 1))
    for _ in range(MAX_ATTEMPTS + 1):
        read_next()
        read_next()  # it waits first
        sql("UPDATE agenda_document_texts SET next_attempt_at = now() WHERE next_attempt_at IS NOT NULL")
    assert len(asked) == MAX_ATTEMPTS


@pytest.mark.parametrize("answer", [RuntimeError("damaged"), (["one", ""], [2], True), (["one"], [], False)], ids=["fails", "goes on", "done"])
def test_what_was_read_is_kept_for_that_attachment_and_that_file_only(attached, monkeypatch, answer):
    from app.modules.agendas import document_texts

    _, document = attached
    # A copied agenda has the same file.
    copied = sql(
        "INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
        "SELECT agenda_item_id, 2, title, filename, content_type, size_bytes, sha256, object_key FROM agenda_documents WHERE id = %s RETURNING id", document)[0]
    sql("INSERT INTO agenda_document_texts (document_id, object_key, text) VALUES (%s, 'agendas/bid.pdf', 'kept')", copied)
    stored = "SELECT text, next_attempt_at IS NULL, pages_left FROM agenda_document_texts WHERE document_id = %s"
    _, read_next = _reads(monkeypatch, answer, answer)
    read_next()
    assert sql(stored, copied) == ("kept", True, [])

    give = document_texts.read_part

    def replaced_meanwhile(*args):
        sql("UPDATE agenda_document_texts SET object_key = 'agendas/other.pdf', text = 'newer', next_attempt_at = NULL, pages_left = '{}' "
            "WHERE document_id = %s", document)
        return give(*args)

    monkeypatch.setattr(document_texts, "read_part", replaced_meanwhile)
    sql("UPDATE agenda_document_texts SET next_attempt_at = now() WHERE document_id = %s", document)
    read_next()
    assert sql(stored, document) == ("newer", True, [])
