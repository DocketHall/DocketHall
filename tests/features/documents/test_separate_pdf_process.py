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

"""PDFs that people send are read in a separate process with limits, so that a bad one cannot stop the site."""

import base64
import io
import subprocess
import sys

from fastapi import HTTPException
from PIL import Image
import pymupdf
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject

from app.processes import separate_process
from app.pdf import document_worker
from app.pdf.ocr import extract_pdf_document
from app.pdf.ua import data_table_html, render_pdf_ua
from app.pdf_accessibility import remediate, repair_worker
from tests.support.paths import REPO

SENTENCE = "The council will consider the contract for snow removal at its next meeting."
DAMAGED = b"%PDF-1.7\n%corrupt-body-not-valid"


def png(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), "navy").save(out, format="PNG")
    return out.getvalue()


PICTURE = png(200, 200)


def text_pdf(*pages: str, **saving) -> bytes:
    with pymupdf.open() as doc:
        for text in pages or (SENTENCE,):
            doc.new_page().insert_text((60, 80), text)
        return doc.tobytes(**saving)


def tagged_pdf() -> bytes:
    picture = f"data:image/png;base64,{base64.b64encode(PICTURE).decode()}"
    return render_pdf_ua(
        "Fees",
        f"<h2>Fees</h2><p>{SENTENCE}</p><ul><li>one</li><li>two</li></ul>"
        f'<p><img alt="Zoning map" src="{picture}" style="width:200px;height:200px"/></p>'
        + data_table_html(["Permit", "Fee"], [["Deck", "$5"], ["Shed", "$7"]]),
    )


def run_text(pdf: bytes, **options):
    return separate_process.run_job(separate_process.WORKER, "text", pdf, **options)


# ------------------------------------------------------------------ limits


def test_a_job_that_takes_too_long_is_stopped():
    with pytest.raises(separate_process.PdfJobError, match="too complex or damaged") as stopped:
        run_text(text_pdf(), seconds=0.01)
    assert stopped.value.status_code == 422


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux enforces the memory limit")
def test_a_job_that_needs_too_much_memory_is_stopped(monkeypatch):
    monkeypatch.setattr(separate_process, "_MEMORY_BYTES", 64 * 1024 * 1024)
    with pytest.raises(separate_process.PdfJobError):
        run_text(text_pdf())


def test_an_answer_fits_up_to_both_limits(monkeypatch):
    monkeypatch.setattr(document_worker, "MAX_TEXT_BYTES", 10)
    assert [document_worker._fits(*sizes, 15) for sizes in ((10, 5), (11, 0), (10, 6))] == [True, False, False]


def test_an_answer_that_is_too_long_is_not_sent(monkeypatch):
    monkeypatch.setattr(separate_process, "_ANSWER_BYTES", 100)
    with pytest.raises(separate_process.PdfJobError):
        run_text(text_pdf())
    with pytest.raises(HTTPException) as refused:
        remediate.remediate_pdf_bytes(text_pdf(), run_ocr=False)
    assert refused.value.status_code == 422


@pytest.mark.parametrize(("result", "most_bytes", "answer"), [
    ("abc", 21, b'{"result": "abc"}\nfile'),
    ("abc", 20, b'{"too_complex": true}\n'),
    ("abcd", 1000, b'{"too_complex": true}\n'),  # the text has a limit of its own
])
def test_the_worker_keeps_to_the_limits_on_text_and_files(result, most_bytes, answer):
    done = subprocess.run(
        [sys.executable, "-c", f"""
from app.pdf import document_worker
document_worker._limit_resources = lambda *_: None
document_worker.MAX_TEXT_BYTES = len('{{"result": "abc"}}')
document_worker.serve({{"job": lambda _: ({result!r}, b"file")}})
""", "60", "1", str(most_bytes)],
        input=b'{"job": "job", "options": {}}\n', capture_output=True, check=True, cwd=REPO / "api",
    )
    assert done.stdout == answer


def test_a_worker_that_answers_with_too_much_is_stopped(monkeypatch):
    monkeypatch.setattr(separate_process, "_LINE_ROOM_BYTES", 10 - separate_process._ANSWER_BYTES)
    with pytest.raises(separate_process.PdfJobError, match="too complex or damaged"):
        run_text(text_pdf())


def test_the_other_process_gets_no_passwords(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    given = {}
    real = separate_process.run_limited
    monkeypatch.setattr(separate_process, "run_limited", lambda *a, **k: given.update(k) or real(*a, **k))
    assert run_text(text_pdf())[0]["pages"][0]["text"] == SENTENCE
    assert "secret" not in str(given["env"])


def test_waiting_for_other_pdfs_ends_with_a_message(monkeypatch):
    monkeypatch.setattr(separate_process, "_WAIT_SECONDS", 0)
    with separate_process._slots, separate_process._slots:
        with pytest.raises(separate_process.PdfJobError, match="busy") as busy:
            extract_pdf_document(text_pdf())
    assert busy.value.status_code == 503
    assert extract_pdf_document(text_pdf())["pages_text"] == [SENTENCE]


# ------------------------------------------------------------------ files that cannot be read


def test_a_damaged_file_is_told_apart_from_one_that_breaks_a_rule():
    with pytest.raises(separate_process.UnreadablePdfError):
        extract_pdf_document(DAMAGED)
    locked = text_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
    with pytest.raises(ValueError, match="protected by a password"):
        extract_pdf_document(locked)


def test_page_counts_skip_only_the_file_that_cannot_be_read(monkeypatch):
    pdfs = [text_pdf("One"), DAMAGED, text_pdf("One", "Two")]
    assert separate_process.page_counts(pdfs) == [1, None, 2]
    monkeypatch.setattr(separate_process, "_COUNT_BATCH_BYTES", 10)  # each in a process of its own
    assert separate_process.page_counts(iter(pdfs)) == [1, None, 2]
    assert separate_process.page_counts([]) == []
    monkeypatch.setattr(separate_process, "_COUNT_SECONDS", 0.01)
    assert separate_process.page_counts(pdfs[:1]) == [None]


# ------------------------------------------------------------------ the jobs themselves


def test_the_text_job_reports_text_styles_and_contents():
    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 60), "RULES", fontsize=18, fontname="hebo")
        doc[0].insert_text((60, 100), SENTENCE, fontsize=10)
        doc.new_page()
        doc.new_page().draw_rect((50, 50, 300, 300))
        doc.set_toc([[1, "Rules", 1]])
        read, made = document_worker.text(doc.tobytes())
    assert made == b"" and read["toc"] == [[1, "Rules", 1]] and read["body_font_size"] == 10.0
    assert [page["only_text"] for page in read["pages"]] == [True, True, False]
    assert read["pages"][0]["text"].split("\n") == ["RULES", SENTENCE]
    assert {line["text"]: line["bold"] for line in read["lines"]} == {"RULES": True, SENTENCE: False}


def test_a_page_is_drawn_in_gray(tmp_path):
    (tmp_path / "a.pdf").write_bytes(text_pdf())
    _, made = document_worker.page_image(b"", path=str(tmp_path / "a.pdf"), page=0, scale=0.5)
    with Image.open(io.BytesIO(made)) as image:
        assert (image.mode, image.format) == ("L", "PNG")
    pdf = text_pdf("One", "Two")
    assert document_worker.page_counts(pdf + DAMAGED, sizes=[len(pdf), len(DAMAGED)])[0] == [2, None]


def test_the_repair_job_sets_details_once():
    about, _ = repair_worker.describe(text_pdf())
    assert about == {"encrypted": False, "pages": 1, "language": "", "title": ""}
    done, pdf = repair_worker.update_details(text_pdf("One", "Two"), title=" Rates ", language="es")
    assert done["title"] == "Rates" and len(done["actions"]) == 3
    assert not pymupdf.open(stream=pdf, filetype="pdf").get_toc()  # a bookmark for every page number helps nobody
    assert repair_worker.describe(pdf)[0]["language"] == "es"
    for title in ("", "Rates"):
        again, _ = repair_worker.update_details(pdf, title=title, language="")
        assert again == {"title": "Rates", "actions": []}


def test_recognised_text_is_placed_on_pages_that_have_none():
    pdf = text_pdf("", "", SENTENCE)
    word = {"text": "Budget", "x0": 60, "y0": 90, "x1": 120, "y1": 104}
    pages, made = repair_worker.add_text_layer(pdf, pages_text=["Budget", "word " * 200_000, "Ignored"], words={"0": [word]})
    assert pages == {"added": [1], "missing": [2]}
    with pymupdf.open(stream=made, filetype="pdf") as doc:
        assert doc[0].search_for("Budget")[0].intersects((60, 90, 120, 104))
        assert "Ignored" not in doc[2].get_text()
    assert repair_worker.add_text_layer(pdf, pages_text=[""] * 3, words={}) == ({"added": [], "missing": []}, b"")


def test_a_tagged_document_keeps_its_structure():
    html = repair_worker._tagged_body_html(tagged_pdf())
    for part in ("<h2>Fees</h2>", "<li>one</li>", '<th scope="col">Permit</th>', "<td>$7</td>", 'alt="Zoning map"'):
        assert part in html
    assert repair_worker._tagged_body_html(text_pdf()) == ""
    assert repair_worker.source_gaps(tagged_pdf()) == []


def test_what_a_web_version_leaves_out_is_listed():
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 60), SENTENCE)
        page.insert_image((60, 100, 260, 300), stream=PICTURE)
        for row in range(3):
            for column in range(3):
                box = pymupdf.Rect(60 + column * 100, 400 + row * 30, 160 + column * 100, 430 + row * 30)
                page.draw_rect(box)
                page.insert_text((box.x0 + 5, box.y0 + 20), f"{row}{column}")
        doc.new_page().insert_image((0, 0, 595, 842), stream=PICTURE, keep_proportion=False)
        untagged = doc.tobytes()
    assert {gap["id"] for gap in repair_worker.source_gaps(untagged)} == {"images-1", "tables-1", "page-2"}

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(tagged_pdf())))
    for obj in writer._objects:
        if isinstance(obj, DictionaryObject):
            obj.pop("/Alt", None)
            if obj.get("/S") == "/TH":
                obj[NameObject("/S")] = NameObject("/TD")
    out = io.BytesIO()
    writer.write(out)
    assert {gap["id"] for gap in repair_worker.source_gaps(out.getvalue())} == {"figures-1", "table-1"}


def test_attachments_and_packets_are_read_in_the_separate_process(monkeypatch):
    from app.registry import tool_helpers
    from app.modules.agendas import schema

    pdf = text_pdf(SENTENCE, "Second page", "Third page")
    assert "Third page" in schema.extract_pdf_text(pdf)
    assert schema.extract_pdf_text(pdf, max_chars=20) == SENTENCE[:20]
    text, truncated = tool_helpers.extract_document_text("memo.pdf", "application/pdf", pdf)
    assert SENTENCE in text and "Third page" in text and not truncated
    assert tool_helpers.extract_document_text("memo.pdf", "application/pdf", pdf, max_chars=20)[1]

    def stopped(*_args, **_options):
        raise separate_process.PdfJobError("stopped")

    monkeypatch.setattr(schema, "run_job", stopped)
    monkeypatch.setattr(tool_helpers, "run_job", stopped)
    assert schema.extract_pdf_text(pdf) == ""
    with pytest.raises(ValueError, match="stopped"):
        tool_helpers.extract_document_text("memo.pdf", "application/pdf", pdf)
