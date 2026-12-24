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

from pypdf import PdfReader, PdfWriter

from tests.support.payments import ok, sql, uid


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
        section = ok(admin_client.post("/api/codification/sections", json={
            "chapter_id": chapter["id"], "section_number": f"{n}-{uid()}", "title": f"Map {n}", "is_published": True, "sort_order": n}), 201)
        key = f"codification/{uid()}.pdf"
        document_storage().put_object(document_bucket(), key, io.BytesIO(data), length=len(data))
        sql("UPDATE code_sections SET object_key = %s WHERE id = %s", key, section["id"])

    def counted():
        res = anon_client.get("/api/codification/public/full.pdf")
        assert res.status_code == 200, res.text[:300]
        text = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(res.content)).pages)
        code_pdfs._FULL_CODE_PDF_CACHE.clear()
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
