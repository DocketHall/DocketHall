"""The checks say what is true of a stamped scan, a locked file and a title that is not text."""

import io

import pytest
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import NameObject, NullObject

from app.pdf.check import check_pdf_compliance, problem_in_words
from app.pdf.ua import render_pdf_ua


def _result(data: bytes, check_id: str) -> dict:
    return next(c for c in check_pdf_compliance(data)["checks"] if c["id"] == check_id)


def _page_with_a_full_picture(typed: str) -> bytes:
    import pymupdf as fitz

    out = io.BytesIO()
    Image.new("RGB", (85, 110), "white").save(out, format="PNG")
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_image(page.rect, stream=out.getvalue())
        page.insert_text((40, 40), typed)
        return doc.tobytes()


@pytest.mark.parametrize(("typed", "status"), [
    pytest.param("RECEIVED by the town clerk", "warn", id="a stamp"),
    pytest.param("Filed in the sample court on 5 January, 3:15 PM, case 0001, page 1 of 3\n" * 2 + "RECEIVED", "warn", id="a filing line too"),
    pytest.param("A page of typed words over a picture.\n" * 8, "pass", id="real text"),
])
def test_a_scan_with_only_a_typed_stamp_is_not_passed(typed, status):
    assert _result(_page_with_a_full_picture(typed), "text")["status"] == status


@pytest.mark.parametrize(("password", "readable"), [("", True), ("secret", False)])
def test_a_locked_file_is_described_by_what_the_lock_stops(password, readable):
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    writer.encrypt(user_password=password, owner_password="owner")
    out = io.BytesIO()
    writer.write(out)
    check = _result(out.getvalue(), "encryption")
    detail = check["detail"]
    assert problem_in_words(check) == detail  # what staff read
    assert ("may still read it" in detail) is readable
    assert ("nobody can read it without the password" in detail) is not readable


def test_a_null_title_counts_as_no_title():
    writer = PdfWriter(clone_from=io.BytesIO(render_pdf_ua("Notice", "<h1>Notice</h1>")))
    writer._info.get_object()[NameObject("/Title")] = NullObject()
    out = io.BytesIO()
    writer.write(out)
    assert _result(out.getvalue(), "title")["status"] == "fail"


def test_a_refusal_names_what_failed_and_what_stops_it_and_nothing_that_passed():
    from app.pdf_accessibility import companions

    checks = [{"id": f"c{i}", "status": status, "label": f"Check {i}", "detail": f"Detail {i}."} for i, status in enumerate(("pass", "fail", "warn", "warn"))]
    said = " ".join(companions._problems({"checks": checks, "strict_blockers": ["c2"]}))
    assert [number for number in range(4) if f"etail {number}." in said] == [1, 2]
