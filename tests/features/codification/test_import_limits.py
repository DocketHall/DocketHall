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

"""Importing many files at once: how much one request may bring in, and what staff are told when it fails."""

import asyncio
import io
import threading
import zipfile

import pytest
from fastapi import HTTPException, UploadFile

from tests.support.backup import attach_pdf, make_chapter, make_section
from tests.features.documents.test_stored_pdf_repair import text_pdf
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.uploads import limit_size

URL = "/api/codification"
SECRET = "refused by 10.0.0.7 with key sk-12345"


def pdf(size=20) -> bytes:
    """Starts like a PDF and cannot be read, so an import reports it by name."""
    return b"%PDF-".ljust(size, b"0")


def zipped(*names, size=20):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.writestr(name, pdf(size))
    return "code.zip", out.getvalue()


def import_files(client, *files):
    return client.post(f"{URL}/import-pdfs", files=[("files", (name, data, "application/octet-stream")) for name, data in files])


@pytest.fixture()
def fetched(monkeypatch):
    """Every PDF address that was asked for. None can be reached."""
    from app.modules.codification import bulk_workers, import_reading, section_text

    asked = []

    def fetch(url):
        asked.append(url)
        raise RuntimeError(SECRET)

    for module in (import_reading, section_text, bulk_workers):
        monkeypatch.setattr(module, "fetch_public_pdf_bytes", fetch)
    return asked


def test_at_most_fifty_files(admin_client):
    res = import_files(admin_client, *[(f"{n}.pdf", b"x") for n in range(51)])
    assert (res.status_code, res.json()["detail"]) == (400, "Cannot import more than 50 files per request")
    assert import_files(admin_client, *[(f"{n}.pdf", b"x") for n in range(50)]).status_code == 200


def test_at_most_fifty_addresses(admin_client, fetched):
    items = [{"url": f"https://example.com/{n}.pdf"} for n in range(51)]
    res = admin_client.post(f"{URL}/import-urls", json={"items": items})
    assert (res.status_code, res.json()["detail"]) == (400, "Cannot import more than 50 URLs per request")
    assert fetched == []


@pytest.mark.parametrize("files", [[zipped("a.pdf", "b.pdf", "c.pdf")], [zipped("a.pdf", "b.pdf"), ("c.pdf", pdf())]])
def test_files_inside_a_zip_count_too(admin_client, monkeypatch, files):
    from app.modules.codification import import_reading

    monkeypatch.setattr(import_reading, "MAX_IMPORT_FILES", 2)
    out = ok(import_files(admin_client, *files))
    assert [f["filename"] for f in out["failed"]] == ["a.pdf", "b.pdf"]
    assert out["warnings"] == ["c.pdf: skipped (exceeds 2-file import limit)"]


@pytest.mark.parametrize("files", [[zipped("a.pdf", "b.pdf", size=600)], [zipped("a.pdf", size=600), ("b.pdf", pdf(500))]])
def test_the_unpacked_size_of_all_files_is_limited(admin_client, monkeypatch, files):
    from app.modules.codification import import_reading

    monkeypatch.setattr(import_reading, "MAX_ZIP_UNCOMPRESSED_BYTES", 1000)
    out = ok(import_files(admin_client, *files))
    assert [f["filename"] for f in out["failed"]] == ["a.pdf"]
    assert out["warnings"] == ["b.pdf: skipped (exceeds cumulative import size limit)"]


def test_a_pdf_over_its_own_limit_is_left_out(admin_client, monkeypatch):
    limit_size(monkeypatch, "CODE_PDF", 20)
    out = ok(import_files(admin_client, ("a.pdf", pdf(20)), ("b.pdf", pdf(21)), zipped("c.pdf"), zipped("d.pdf", size=21)))
    assert [f["filename"] for f in out["failed"]] == ["a.pdf", "c.pdf"], "read, and found to be damaged"
    assert out["warnings"] == ["b.pdf: skipped (The file must be 0 MB or smaller)", "code.zip/d.pdf: skipped (exceeds zip extraction size limit)"]


def test_one_zip_may_not_unpack_to_more_than_an_import_holds(admin_client, monkeypatch):
    from app.modules.codification import url_discovery

    monkeypatch.setattr(url_discovery, "MAX_ZIP_UNCOMPRESSED_BYTES", 40)
    out = ok(import_files(admin_client, zipped("a.pdf", "b.pdf", "c.pdf")))
    assert [f["filename"] for f in out["failed"]] == ["a.pdf", "b.pdf"]
    assert out["warnings"] == ["code.zip/c.pdf: skipped (exceeds zip extraction size limit)"]


@pytest.mark.parametrize(("path", "body"), [
    ("import-tree", {"chapters": [{}] * 201}),
    ("sections/bulk-action", {"section_ids": [1] * 501, "action": "publish"}),
])
def test_lists_are_limited(admin_client, path, body):
    assert admin_client.post(f"{URL}/{path}", json=body).status_code == 422


def test_at_most_fifty_pdfs_are_read_again_at_once(admin_client, fetched):
    chapter = make_chapter(admin_client)
    sql("INSERT INTO code_sections (chapter_id, section_number, title, source_pdf_url) "
        "SELECT %s, n::text, 'Fences', 'https://example.com/a.pdf' FROM generate_series(1, 51) n", chapter)
    ids = sql("SELECT array_agg(id) FROM code_sections WHERE chapter_id = %s", chapter)[0]

    url = f"{URL}/sections/bulk-action"
    res = admin_client.post(url, json={"section_ids": ids, "action": "reextract"})
    assert res.status_code == 400 and "at most 50" in res.json()["detail"], "refused without a question"
    assert fetched == []
    done = ok(agree(admin_client, "POST", url, json={"section_ids": ids[:50], "action": "reextract"}))
    assert len(done["failed"]) == len(fetched) == 50


@pytest.mark.parametrize(("target", "message"), [({}, "target_chapter_id is required"), ({"target_chapter_id": 10**8}, "Target chapter not found")])
def test_a_move_to_no_chapter_is_refused_without_a_question(admin_client, target, message):
    res = admin_client.post(f"{URL}/sections/bulk-action", json={"section_ids": [make_section(admin_client)], "action": "move_chapter", **target})
    assert res.status_code == 400 and message in res.json()["detail"]


@pytest.mark.parametrize(("path", "message"), [
    ("import-urls", "Failed to fetch or parse PDF"),
    ("import-linked-pdfs", "Failed to fetch or parse PDF"),
    ("sections/bulk-action", "Failed to re-extract PDF"),
])
def test_a_failed_download_is_reported_without_inner_details(admin_client, fetched, path, message):
    link = "https://example.com/a.pdf"
    section = make_section(admin_client, source_pdf_url=link)
    bodies = {"import-urls": {"items": [{"url": link}]}, "import-linked-pdfs": {}, "sections/bulk-action": {"section_ids": [section], "action": "reextract"}}
    res = agree(admin_client, "POST", f"{URL}/{path}", json=bodies[path])
    assert [f["error"] for f in ok(res)["failed"]] == [message]
    assert fetched == [link]
    assert "sk-12345" not in res.text


def test_a_section_that_cannot_move_is_reported_without_inner_details(admin_client):
    source, target = make_chapter(admin_client), make_chapter(admin_client)
    make_section(admin_client, target)
    section = make_section(admin_client, source, "1-2")
    sql("UPDATE code_sections SET section_number = '1-1' WHERE id = %s", section)  # two that already share a number
    out = ok(agree(admin_client, "POST", f"{URL}/sections/bulk-action", json={
        "section_ids": [section], "action": "move_chapter", "target_chapter_id": target}))
    assert [f["error"] for f in out["failed"]] == ["Conflict moving section 1-1 to target chapter"]
    assert sql("SELECT chapter_id FROM code_sections WHERE id = %s", section) == (source,)


@pytest.mark.parametrize("action", ["unpublish", "delete", "reextract"])
def test_a_demo_site_refuses_bulk_changes(admin_client, monkeypatch, fetched, action):
    section = make_section(admin_client, source_pdf_url="https://example.com/a.pdf")
    monkeypatch.setenv("DEMO_MODE", "true")
    res = admin_client.post(f"{URL}/sections/bulk-action", json={"section_ids": [section], "action": action})
    assert res.status_code == 403 and "demo" in res.json()["detail"].lower()
    assert sql("SELECT is_published FROM code_sections WHERE id = %s", section) == (True,)
    assert fetched == []


def test_a_demo_site_never_downloads_linked_pdfs(admin_client, monkeypatch, fetched):
    """The worker checks again itself, whatever called it."""
    from app.modules.codification import bulk_workers

    make_section(admin_client, source_pdf_url="https://example.com/a.pdf")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr(bulk_workers, "ask_to_sync", lambda *_, **__: None)
    out = bulk_workers._run_bulk_linked_worker(bulk_workers.BulkImportLinkedIn(), {"username": "admin"})
    assert len(out["failed"]) == 1
    assert fetched == []


def test_a_stored_pdf_over_the_limit_is_not_read(admin_client, monkeypatch):
    section = make_section(admin_client)
    attach_pdf(section)
    limit_size(monkeypatch, "CODE_PDF", 10)
    res = admin_client.post(f"{URL}/sections/{section}/extract-pdf")
    assert (res.status_code, res.json()["detail"]) == (400, "Stored PDF exceeds size limit")
    out = ok(agree(admin_client, "POST", f"{URL}/sections/bulk-action", json={"section_ids": [section], "action": "reextract"}))
    assert [f["error"] for f in out["failed"]] == ["Stored PDF exceeds size limit"]


def test_a_stored_pdf_exactly_at_the_limit_is_read(admin_client, monkeypatch):
    section, stored = make_section(admin_client), text_pdf()
    attach_pdf(section, stored)
    limit_size(monkeypatch, "CODE_PDF", len(stored))
    ok(admin_client.post(f"{URL}/sections/{section}/extract-pdf"))
    assert ok(agree(admin_client, "POST", f"{URL}/sections/bulk-action", json={"section_ids": [section], "action": "reextract"}))["failed"] == []


@pytest.mark.parametrize(("name", "value", "status", "message"), [
    ("JOB_SECONDS", 0.01, 422, "too complex or damaged"), ("_WAIT_SECONDS", 0, 503, "busy"),
])
def test_a_stored_pdf_that_cannot_be_read_in_time_is_reported(admin_client, monkeypatch, name, value, status, message):
    from app import separate_process

    section = make_section(admin_client)
    attach_pdf(section)
    monkeypatch.setattr(separate_process, name, value)
    if name == "_WAIT_SECONDS":
        monkeypatch.setattr(separate_process, "_slots", threading.BoundedSemaphore(1))
        separate_process._slots.acquire()
    res = admin_client.post(f"{URL}/sections/{section}/extract-pdf")
    assert res.status_code == status and message in res.json()["detail"]


def import_tree(client, sections, **chapter):
    return agree(client, "POST", f"{URL}/import-tree", json={"chapters": [{"code_prefix": "Ch. 9", "title": "Animals", **chapter, "sections": sections}]})


@pytest.mark.parametrize(("field", "limit"), [
    ("section_number", 64), ("summary", 4000), ("body", 500_000), ("ordinance_ref", 120), ("effective_date", 40),
])
def test_an_imported_section_has_the_limits_of_the_section_form(admin_client, field, limit):
    child = {"section_number": "9-1", "title": "Dogs", field: "9" * (limit + 1)}
    res = import_tree(admin_client, [{"section_number": "9", "title": "Animals", "children": [child]}])
    assert res.status_code == 400
    name = "9" * 63 + "…" if field == "section_number" else "9-1"
    assert res.json()["detail"].startswith(
        f"Section {name}: the {field.replace('_', ' ')} is {limit + 1:,} characters long, and at most {limit:,} are allowed"
    )
    assert sql("SELECT count(*) FROM code_chapters WHERE code_prefix = 'Ch. 9'") == (0,)

    child[field] = "9" * limit
    assert ok(import_tree(admin_client, [{"section_number": "9", "title": "Animals", "children": [child]}]))["children_created"] == 1


def test_a_heading_too_long_for_a_title_is_shortened_and_named(admin_client):
    out = ok(import_tree(admin_client, [{"section_number": "9-1", "title": "Dogs " * 100, "article": "Pets " * 100}], title="Animals " * 50))
    title, article = sql("SELECT title, article FROM code_sections WHERE section_number = '9-1'")
    assert len(title) <= 300 and title.startswith("Dogs Dogs") and title.endswith("…")
    assert len(article) <= 200
    assert len(sql("SELECT title FROM code_chapters WHERE code_prefix = 'Ch. 9'")[0]) <= 250
    assert out["warnings"] == ["Section 9-1: the title was shortened to 300 characters. Compare it with the PDF."]


def test_an_import_with_a_table_too_big_to_print_names_the_section(admin_client):
    wide = "|" + "a|" * 101 + "\n|" + "-|" * 101
    res = import_tree(admin_client, [{"section_number": "9-1", "title": "Dogs", "body": wide}])
    assert res.status_code == 400
    assert res.json()["detail"].startswith("Section 9-1: The table that starts") and "at most 100" in res.json()["detail"]


def test_one_section_that_breaks_a_limit_does_not_stop_a_bulk_change(admin_client):
    chapter = make_chapter(admin_client)
    bad, good = make_section(admin_client, chapter, "1-1"), make_section(admin_client, chapter, "1-2")
    sql("UPDATE code_sections SET body = %s WHERE id = %s", "Uses\nallowed\n\n|" + "a|" * 101 + "\n|" + "-|" * 101, bad)
    sql("UPDATE code_sections SET body = %s WHERE id = %s", "Setbacks\nare measured from the line.", good)
    out = ok(agree(admin_client, "POST", f"{URL}/sections/bulk-action", json={"section_ids": [bad, good], "action": "reformat"}))
    assert out["affected"] == 1
    assert [f["section_number"] for f in out["failed"]] == ["1-1"] and "at most 100" in out["failed"][0]["error"]


def test_uploads_are_read_just_past_their_limit(monkeypatch):
    """One byte more shows that a file is too large, and no more than that is read."""
    from app.modules.codification import bulk_import

    limit_size(monkeypatch, "CODE_PDF", 100)
    limit_size(monkeypatch, "CODE_IMPORT", 250)
    monkeypatch.setattr(bulk_import, "MAX_ZIP_UNCOMPRESSED_BYTES", 300)

    def read(*files):
        uploads = [UploadFile(io.BytesIO(b"x" * size), filename=name) for name, size in files]
        return [len(raw) for _, _, raw in asyncio.run(bulk_import._read_uploads(uploads))]

    assert read(("a.PDF", 500), ("b.pdf", 100)) == [101, 100]
    assert read(("a.zip", 250)) == [250]
    assert read(("a.zip", 300)) == [251]
    assert read(("a.zip", 200), ("b.pdf", 100)) == [200, 100]
    with pytest.raises(HTTPException) as refused:
        read(("a.zip", 201), ("b.pdf", 100))
    assert refused.value.status_code == 413
