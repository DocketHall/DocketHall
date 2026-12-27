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

"""The whole City Code as one PDF: how much attached material one request may read."""

import io

import pytest
from pypdf import PdfReader, PdfWriter

from tests.support.backup import make_chapter
from tests.support.payments import ok, sql, uid
from tests.support.platform import stored
from tests.support.questions import agree


def _pdf():
    writer, out = PdfWriter(), io.BytesIO()
    writer.add_blank_page(width=612, height=792)
    writer.write(out)
    return out.getvalue()


def test_attached_pdfs_are_read_only_up_to_a_total_size(admin_client, anon_client, monkeypatch):
    from app.storage import document_bucket, document_storage
    from app.modules.codification import code_pdfs

    data = _pdf()
    chapter = ok(admin_client.post("/api/codification/chapters", json={"code_prefix": uid(), "title": "Zoning", "is_published": True}), 201)
    for n in range(3):
        section = ok(agree(admin_client, "POST", "/api/codification/sections", json={
            "chapter_id": chapter["id"], "section_number": f"{n}-{uid()}", "title": f"Map {n}", "sort_order": n}), 201)
        key = f"codification/{uid()}.pdf"
        document_storage().put_object(document_bucket(), key, io.BytesIO(data), length=len(data))
        sql("UPDATE code_sections SET object_key = %s, is_published = TRUE WHERE id = %s", key, section["id"])

    def counted():
        res = anon_client.get("/api/codification/public/full.pdf")
        assert res.status_code == 200, res.text[:300]
        text = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(res.content)).pages)
        sql("UPDATE code_chapters SET description = description || '.'")  # so that it is made again
        assert text.count("The full text of this section is a separate file") == 3
        return " ".join(text.split()).count("separate file (PDF, 1 page)")

    assert code_pdfs._MAX_LINKED_PDF_BYTES == 100 * 1024 * 1024
    assert counted() == 3

    read = []

    class Storage:
        def get_object(self, *where):
            obj = document_storage().get_object(*where)
            whole = obj.read
            obj.read = lambda *size: read.append(whole(*size)) or read[-1]
            return obj

    monkeypatch.setattr(code_pdfs, "document_storage", Storage)
    monkeypatch.setattr(code_pdfs, "_MAX_LINKED_PDF_BYTES", len(data) + 10)
    assert counted() == 1
    # One byte past the limit is enough to tell that a file is too big.
    assert [len(part) for part in read] == [len(data), 11, 11]


URL = "/api/codification/public/full.pdf"


@pytest.fixture()
def made(monkeypatch):
    """Draws a stand-in for the PDF. Lists the titles of the chapters each time."""
    from app.modules.codification import code_pdfs

    seen = []

    def build(city_title, chapters, *_):
        seen.append([c["title"] for c in chapters])
        return b"%PDF-" + b"x" * 200_000 + str(seen[-1]).encode()

    monkeypatch.setattr(code_pdfs, "build_full_code_pdf", build)
    return seen


def _kept():
    return [key for key in stored() if "full_code" in key]


def test_the_pdf_is_made_once_and_sent_from_storage(admin_client, anon_client, made, monkeypatch):
    from app.modules.codification import code_pdfs

    make_chapter(admin_client, title="Zoning")
    first = anon_client.get(URL)
    assert first.headers["content-length"] == str(len(first.content))
    monkeypatch.setattr(code_pdfs, "load_tree", lambda *_, **__: pytest.fail("Read the whole code again"))
    again = anon_client.get(URL, params={"download": True})
    assert again.content == first.content and again.headers["content-type"] == "application/pdf"
    assert first.headers["content-disposition"].startswith("inline")
    assert again.headers["content-disposition"].startswith("attachment")
    assert made == [["Zoning"]]


def test_another_server_process_uses_the_stored_pdf(admin_client, anon_client, made, monkeypatch):
    from app.modules.codification import code_pdfs

    make_chapter(admin_client, title="Zoning")
    first = anon_client.get(URL).content
    monkeypatch.setattr(code_pdfs, "_FULL_CODE_KEYS", {})
    assert anon_client.get(URL).content == first
    assert len(made) == 1


def test_a_change_replaces_the_stored_pdf(admin_client, anon_client, made):
    make_chapter(admin_client, title="Zoning")
    hidden = make_chapter(admin_client, title="Animals")
    anon_client.get(URL)
    before = _kept()
    ok(admin_client.patch(f"/api/codification/chapters/{hidden}", json={"is_published": False}))
    assert b"Animals" not in anon_client.get(URL).content
    assert made[-1] == ["Zoning"]
    (after,) = _kept()
    assert before != [after]


def test_a_new_city_title_is_on_the_pdf(admin_client, anon_client, made):
    make_chapter(admin_client)
    anon_client.get(URL)
    sql("UPDATE site_settings SET city_title = 'Elmwood'")
    assert "Elmwood" in anon_client.get(URL).headers["content-disposition"]
    assert len(made) == 2


def test_the_pdf_is_sent_when_it_cannot_be_stored(admin_client, anon_client, made, monkeypatch):
    from app.modules.codification import code_pdfs

    def full(*_, **__):
        raise OSError("The disk is full")

    make_chapter(admin_client, title="Zoning")
    monkeypatch.setattr(code_pdfs, "staged_object", full)
    for _ in range(2):
        res = anon_client.get(URL)
        assert (res.status_code, res.headers["content-type"]) == (200, "application/pdf")
        assert b"Zoning" in res.content
    assert len(made) == 2 and _kept() == []


def test_the_storage_screen_counts_the_pdf_as_in_use(admin_client, anon_client, made):
    make_chapter(admin_client)
    anon_client.get(URL)
    items = ok(admin_client.get("/api/backup/storage?grace_hours=0"))["items"]
    assert [(i["status"], i["references"]) for i in items if "full_code" in i["key"]] == [("referenced", ["Full City Code PDF"])]
