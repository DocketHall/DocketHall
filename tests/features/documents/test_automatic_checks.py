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
"""What the automatic checks of a PDF notice, and what the strict publishing policy makes of it."""

import base64
import io

from PIL import Image
import pymupdf
import pytest

from app.pdf.check_office import _office_language_check
from app.pdf.check_worker import inspect_pdf, titles_disagree
from app.pdf.ua import render_pdf_ua
from app.pdf_accessibility import repair_worker

SENTENCE = "The council will consider the contract for snow removal at its next meeting."
BREAK = '<p style="page-break-before: always">More about the contract for snow removal.</p>'


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (200, 200), "navy").save(out, format="PNG")
    return out.getvalue()


def picture(alt: str) -> str:
    return f'<p><img alt="{alt}" src="data:image/png;base64,{base64.b64encode(png()).decode()}"/></p>'


def tagged(body: str = f"<h1>Snow removal</h1><p>{SENTENCE}</p>", title: str = "Snow removal", **options) -> bytes:
    return render_pdf_ua(title, body, **options)


def rewritten(pdf: bytes, old: bytes, new: bytes) -> bytes:
    """The PDF with a change to the drawing instructions of its first page."""
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        [xref] = doc[0].get_contents()
        data = doc.xref_stream(xref)
        assert old in data
        doc.update_stream(xref, data.replace(old, new, 1))
        return doc.tobytes()


def scan(hidden: str = "", visible: str = "") -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_image(page.rect, stream=png(), keep_proportion=False)
        if hidden:
            page.insert_text((60, 80), hidden, render_mode=3)
        if visible:
            page.insert_text((60, 120), visible)
        return doc.tobytes()


def result(pdf: bytes, check: str, **options) -> tuple[str, str]:
    found = next(c for c in inspect_pdf(pdf, "a.pdf", **options)["checks"] if c["id"] == check)
    return found["status"], found["detail"]


# ------------------------------------------------------------------ the strict policy


def test_a_good_file_passes_the_strict_policy():
    report = inspect_pdf(tagged(), "a.pdf", expected_title="Snow removal contract")
    assert report["compliant"] and report["strict_compliant"] and report["strict_blockers"] == []


@pytest.mark.parametrize(("pdf", "expected_title", "blocker"), [
    (tagged(f"<h1>Snow</h1><p>{SENTENCE}</p>{picture('image')}"), "", "alt_text"),
    (tagged(f"<p>{SENTENCE}</p>{BREAK}"), "", "headings"),
    (tagged(), "Fence permit", "title_match"),
])
def test_a_warning_that_hides_content_stops_only_the_strict_policy(pdf, expected_title, blocker):
    report = inspect_pdf(pdf, "a.pdf", expected_title=expected_title)
    assert report["compliant"] and not report["strict_compliant"]
    assert report["strict_blockers"] == [blocker]


def test_other_warnings_do_not_stop_the_strict_policy():
    report = inspect_pdf(tagged(f"<h1>Snow</h1><p>{SENTENCE}</p><table><tr><td>One</td></tr></table>"), "a.pdf")
    assert {c["id"]: c["status"] for c in report["checks"]}["table_headers"] == "warn"
    assert report["strict_compliant"]


def test_what_fails_is_a_blocker_too():
    report = inspect_pdf(scan(), "a.pdf")
    assert {"tagged", "text", "language"} <= set(report["strict_blockers"]) and not report["strict_compliant"]


# ------------------------------------------------------------------ titles


@pytest.mark.parametrize(("title", "record", "disagree"), [
    ("City Council Packet March 3, 2026", "Regular meeting — Packet (7 Apr 2026)", True),
    ("City Council Agenda 4/7/2026", "Regular meeting — Packet (7 Apr 2026)", False),
    ("City Council Agenda", "City Council Regular Meeting — Packet (7 Apr 2026)", False),
    ("Minutes of March 3, 2026, approved April 7, 2026", "Council — Minutes (3 Mar 2026)", False),
    ("Planning Commission Agenda", "Parks Committee — Packet (7 Apr 2026)", True),
    ("Fee schedule, adopted 2025-12-01", "Fee schedule from 2026-01-01", False),
])
def test_titles_of_another_meeting_or_body_disagree(title, record, disagree):
    assert titles_disagree(title, record) is disagree


def test_a_record_named_after_its_file_says_nothing_about_the_title():
    assert "title_match" not in {c["id"] for c in inspect_pdf(tagged(), "a.pdf", expected_title="scan-0042.pdf")["checks"]}


def test_the_check_of_one_file_can_be_told_what_it_is_for(admin_client):
    def checks(**data):
        res = admin_client.post("/api/pdf/check", files={"file": ("a.pdf", tagged(), "application/pdf")}, data=data)
        assert res.status_code == 200, res.text
        return {c["id"] for c in res.json()["checks"]}

    assert "title_match" in checks(expected_title="Fence permit")
    assert "title_match" not in checks()


# ------------------------------------------------------------------ text


def test_a_page_with_a_few_words_has_text():
    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 80), "Exhibit A")
        assert result(doc.tobytes(), "text")[0] == "pass"
        doc.new_page().insert_image((0, 0, 595, 842), stream=png(), keep_proportion=False)
        assert result(doc.tobytes(), "text") == ("fail", "Page 2 is a picture with no selectable text.")
    with pymupdf.open() as doc:
        doc.new_page()
        assert result(doc.tobytes(), "text")[0] == "fail"


def test_text_hidden_behind_a_picture_is_still_reported():
    status, detail = result(scan(hidden=SENTENCE), "text")
    assert status == "warn" and "Page 1" in detail and "OCR" in detail
    assert result(scan(visible="\n".join([SENTENCE] * 4)), "text")[0] == "pass"
    # A full page of picture with only a line of typed text is how a stamped scan looks
    assert result(scan(visible=SENTENCE), "text")[0] == "warn"
    assert [gap["id"] for gap in repair_worker.source_gaps(scan(hidden=SENTENCE))] == ["page-1"]


# ------------------------------------------------------------------ tags


def test_marked_content_that_the_tag_tree_does_not_refer_to_is_not_tagged():
    good = tagged()
    assert result(good, "tag_content")[0] == "pass"
    status, detail = result(rewritten(good, b"/MCID 1>>", b"/MCID 77>>"), "tag_content")
    assert status == "fail" and "Page 1" in detail


def test_a_page_number_outside_the_tag_tree_does_no_harm():
    """Earlier versions of the app made such files, and cities have them on record."""
    footer = b"/Artifact\n<</Type /Pagination/Subtype /Footer>>"
    assert result(rewritten(tagged(), footer, b"/Span\n<</MCID 77>>"), "tag_content")[0] == "pass"


# ------------------------------------------------------------------ web versions


def test_a_web_version_keeps_links():
    html = repair_worker._tagged_body_html(tagged(
        '<h1 id="top">Snow</h1><p>Read <a href="https://city.example.gov/a?b=1&amp;c=2">the contract</a> or '
        '<a href="mailto:clerk@city.example.gov">write to us</a>, or go <a href="#top">up</a>.</p>'
    ))
    assert '<a href="https://city.example.gov/a?b=1&amp;c=2">the contract</a>' in html
    assert '<a href="mailto:clerk@city.example.gov">write to us</a>' in html
    assert html.count("<a ") == 2 and "up" in html


def test_a_web_version_leaves_out_page_footers_and_says_what_else_is_missing():
    pdf = tagged(f"<h1>Snow</h1><p>{SENTENCE}</p>{BREAK}")
    html = repair_worker._tagged_body_html(pdf)
    assert "Page 1" not in html and "Page 2" not in html
    assert SENTENCE in html and "More about the contract" in html
    assert repair_worker.source_gaps(pdf) == []

    dropped = rewritten(pdf, b"/MCID 1>>", b"/MCID 77>>")
    assert SENTENCE not in repair_worker._tagged_body_html(dropped)
    assert [gap["id"] for gap in repair_worker.source_gaps(dropped)] == ["untagged-1"]


@pytest.mark.parametrize(("language", "status"), [("es", "pass"), ("en-US", "pass"), ("hmn", "pass"), ("not a language!!", "fail"), ("xx", "fail"), ("", "fail")])
def test_only_a_real_language_passes(language, status):
    with pymupdf.open(stream=tagged(), filetype="pdf") as doc:
        doc.xref_set_key(doc.pdf_catalog(), "Lang", f"({language})")
        found = inspect_pdf(doc.tobytes(), "a.pdf")["checks"]
    assert {c["id"]: c["status"] for c in found}["language"] == status


@pytest.mark.parametrize(("name", "language", "status"), [
    ("a.docx", "es", "pass"), ("a.docx", "Spanish", "fail"), ("a.docx", "", "fail"), ("a.xlsx", "es", "pass"), ("a.xlsx", "Spanish", "warn"), ("a.xlsx", "", "warn"),
])
def test_an_office_file_needs_a_real_language_too(name, language, status):
    check = _office_language_check(name[1:], language)
    assert (check["status"], "Spanish" in check["detail"]) == (status, language == "Spanish")
