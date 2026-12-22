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

"""Large or unusual text and files are handled in bounded time, and normal ones come out unchanged."""
import io
from pathlib import Path
import random
import re
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))

pytest.importorskip("fastapi")
pytest.importorskip("weasyprint")

from fastapi import HTTPException  # noqa: E402

from app import (  # noqa: E402  (pdf_check first, the order the application loads them in)
    pdf_check,
    pdf_companions,
    render_limits,
)
from app.agenda_pdf import doc_renderers  # noqa: E402
from app.codification_parser import clean_pdf_pages, split_section_body_into_children  # noqa: E402
from app.codification_parser import ocr_and_clean, tree_parser  # noqa: E402

MAX_BODY = 500_000
GENEROUS_SECONDS = 20  # the earlier patterns needed minutes for these


def _fill(unit: str, before: str = "", after: str = "", size: int = MAX_BODY) -> str:
    return before + unit * ((size - len(before) - len(after)) // len(unit)) + after


# ------------------------------------------------------------------ city code text
@pytest.mark.parametrize(
    "text",
    [
        _fill("a"),
        _fill("ab-\n"),
        _fill("."),
        _fill("I", "CHAPTER ", "!"),
        _fill("1-", "TITLE ", "!"),
        _fill(" ", "x", "x"),
        _fill("\n", "x", "x"),
        _fill("|a|\n"),
        _fill("a\n"),
        _fill("A. x\n\n", "CHAPTER 1\n\nCHAPTER 2\n\n"),
    ],
    ids=["letters", "hyphens", "dots", "numerals", "dashes", "spaces", "blank-lines", "table", "short-lines", "loose-text"],
)
def test_longest_section_text_is_cleaned_and_split_in_bounded_time(text):
    start = time.perf_counter()
    cleaned = clean_pdf_pages([text])
    split_section_body_into_children(cleaned, "1")
    tree_parser._detect_multi_section_book([p for p in cleaned.split("\n\n") if p], "", [])
    tree_parser._is_toc_block(text)
    for module in (ocr_and_clean, tree_parser):
        module._CHAPTER_LINE_RE.match(text)
    assert time.perf_counter() - start < GENEROUS_SECONDS


def test_faster_patterns_match_what_the_earlier_ones_did():
    old_chapter = re.compile(r"^(?:CHAPTER|TITLE)\s+([0-9IVXLCM]+[A-Za-z0-9.-]*)\b(?:\s*[-–—:.]\s*(.+))?$", re.I)
    old_hyphen = re.compile(r"([a-z]{2,})-\n([a-z]{2,})")
    new_hyphen = re.compile(r"(?<![a-z])([a-z]{2,})-\n([a-z]{2,})")
    source = (ROOT / "api/app/codification_parser/ocr_and_clean.py").read_text(encoding="utf-8")
    assert new_hyphen.pattern.replace("\n", "\\n") in source
    rng = random.Random(1)
    for _ in range(20_000):
        line = rng.choice(["CHAPTER ", "Title  ", "chapter"]) + "".join(rng.choice("1IVXa.-: –b") for _ in range(rng.randint(0, 9)))
        want = old_chapter.match(line)
        for module in (ocr_and_clean, tree_parser):
            got = module._CHAPTER_LINE_RE.match(line)
            assert (got and got.groups()) == (want and want.groups()), line
        text = "".join(rng.choice("abcA-\n- ") for _ in range(rng.randint(0, 25)))
        assert new_hyphen.sub(r"\1\2", text) == old_hyphen.sub(r"\1\2", text), repr(text)


def test_ordinary_code_text_keeps_its_layout():
    page = (
        "CHAPTER 1 - GENERAL PROVISIONS\n\nSec. 1-1. Purpose. This chapter regu-\nlates the use of\ncity property.\n\n"
        "Fees ........ 12\n\n| Item | Fee |\n| Permit | $5 |\n\n(a) First rule.\n(b) Second rule."
    )
    assert clean_pdf_pages([page]) == (
        "CHAPTER 1 - GENERAL PROVISIONS\n\nSec. 1-1. Purpose. This chapter regulates the use of city property.\n\n"
        "Fees ........ 12\n\n| Item | Fee |\n| Permit | $5 |\n\n(a) First rule.\n\n(b) Second rule."
    )


# ------------------------------------------------------------------ accessible HTML versions
@pytest.mark.parametrize(
    "body",
    [
        _fill("<p>", size=2**20),
        _fill("<pre>", size=2**20),
        _fill("<div></p>", size=2**20),
        _fill("a,<br>", "<p>", "</p>", size=2**20),
        _fill("(<br>", "<p>", "</p>", size=2**20),
        _fill("<", size=2**20),
    ],
    ids=["open-p", "open-pre", "stray-end", "wrapped-lines", "open-parens", "angle-brackets"],
)
def test_largest_accessible_version_renders_in_bounded_time(body):
    start = time.perf_counter()
    pdf_companions._render_companion_html_page({"title": "T", "html_content": body})
    assert time.perf_counter() - start < GENEROUS_SECONDS


def test_accessible_version_is_formatted_once():
    pdf_companions._clean_companion_body_html.cache_clear()
    for _ in range(3):
        page = pdf_companions._render_companion_html_page({"title": "T", "html_content": "<p>One,<br>two<br>•<br>three</p>"})
    assert "<p>One, two</p>\n<ul>\n<li>three" in page
    assert pdf_companions._clean_companion_body_html.cache_info().misses == 1


# ------------------------------------------------------------------ PDF checks
def _one_page_pdf() -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_pdf_check_stops_at_its_time_limit(monkeypatch, tmp_path):
    slow = tmp_path / "slow.py"
    slow.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.setattr(pdf_check, "_WORKER_PATH", str(slow))
    monkeypatch.setattr(pdf_check, "_CHECK_TIMEOUT_SECONDS", 1)
    start = time.perf_counter()
    with pytest.raises(HTTPException) as stopped:
        pdf_check.check_pdf_compliance(_one_page_pdf())
    assert stopped.value.status_code == 422
    assert time.perf_counter() - start < 15


def test_pdf_check_runs_apart_from_the_server_and_reports_as_before(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "not-for-the-checker")
    seen = {}
    real_run = pdf_check.subprocess.run

    def run(args, **kwargs):
        seen.update(kwargs["env"])
        return real_run(args, **kwargs)

    monkeypatch.setattr(pdf_check.subprocess, "run", run)
    report = pdf_check.check_pdf_compliance(_one_page_pdf(), "naïve \x00.pdf")
    assert report["filename"] == "naïve .pdf"
    assert report["page_count"] == 1 and report["compliant"] is False
    assert "SESSION_SECRET" not in seen
    with pytest.raises(HTTPException) as bad:
        pdf_check.check_pdf_compliance(b"%PDF-1.4 not really a pdf")
    assert bad.value.status_code == 400


# ------------------------------------------------------------------ attachments in agenda packets
def test_sparse_spreadsheet_is_read_within_fixed_rows_and_columns(monkeypatch):
    from openpyxl import Workbook

    wb = Workbook()
    wb.active["A1"] = "First"
    wb.active["XFD1048576"] = "Far corner"
    out = io.BytesIO()
    wb.save(out)
    scanned = []
    real = doc_renderers._row_cells
    monkeypatch.setattr(doc_renderers, "_row_cells", lambda row: scanned.append(len(row)) or real(row))
    html = doc_renderers._render_xlsx_body_html(out.getvalue())
    assert "First" in html and "Far corner" not in html
    assert "Table truncated to first 1 rows" in html
    assert len(scanned) <= doc_renderers._MAX_SCANNED_ROWS + 2
    assert max(scanned) <= doc_renderers._MAX_TABLE_COLS


def test_long_text_attachments_are_shortened_with_a_note():
    limit = doc_renderers._MAX_TEXT_CHARS
    for text in ("word " * limit, "a\n\n" * limit, "a\n" * limit):
        blocks = doc_renderers._text_blocks(text.encode())
        assert blocks[-1] == doc_renderers._SHORTENED_NOTE
        assert sum(map(len, blocks)) <= limit + 200
        assert sum(len(b.splitlines()) for b in blocks) <= doc_renderers._MAX_TEXT_LINES + 1
    assert doc_renderers._text_blocks(b"One\ntwo\n\n\nThree") == ["One\ntwo", "Three"]


# ------------------------------------------------------------------ PDF renders
def test_requests_for_the_same_document_share_one_render():
    gate = render_limits.RenderGate()
    started, finish, calls, results = threading.Event(), threading.Event(), [], []

    def render():
        calls.append(1)
        started.set()
        finish.wait(10)
        return b"pdf"

    threads = [threading.Thread(target=lambda: results.append(gate.run("k", render, public=True))) for _ in range(4)]
    threads[0].start()
    assert started.wait(10)
    for t in threads[1:]:
        t.start()
    time.sleep(0.2)
    finish.set()
    for t in threads:
        t.join(10)
    assert results == [b"pdf"] * 4 and len(calls) == 1


def test_public_renders_are_limited_and_leave_room_for_staff(monkeypatch):
    monkeypatch.setattr(render_limits, "_WAIT_SECONDS", 0.1)
    gate = render_limits.RenderGate(slots=2, public_slots=1)
    started, finish = threading.Event(), threading.Event()

    def slow():
        started.set()
        finish.wait(10)
        return b"slow"

    running = threading.Thread(target=lambda: gate.run("a", slow, public=True))
    running.start()
    assert started.wait(10)
    with pytest.raises(HTTPException) as busy:
        gate.run("b", lambda: b"b", public=True)
    assert busy.value.status_code == 503 and int(busy.value.headers["Retry-After"]) > 0
    assert gate.run("c", lambda: b"staff") == b"staff"
    finish.set()
    running.join(10)
    assert gate.run("b", lambda: b"b", public=True) == b"b"


def test_failed_render_is_not_repeated_for_the_public(monkeypatch):
    gate = render_limits.RenderGate()
    now = [1000.0]
    monkeypatch.setattr(render_limits.time, "monotonic", lambda: now[0])
    calls = []

    def broken():
        calls.append(1)
        raise ValueError("cannot render")

    with pytest.raises(ValueError):
        gate.run("k", broken, public=True)
    for _ in range(5):
        with pytest.raises(HTTPException) as paused:
            gate.run("k", broken, public=True)
        assert paused.value.status_code == 503
    assert len(calls) == 1
    now[0] += 61
    with pytest.raises(ValueError):
        gate.run("k", broken, public=True)
    now[0] += 61  # the second pause is longer
    with pytest.raises(HTTPException):
        gate.run("k", broken, public=True)
    assert gate.run("k", lambda: b"fixed") == b"fixed"
    assert gate.run("k", lambda: b"fixed", public=True) == b"fixed"
