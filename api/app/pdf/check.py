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

"""PDF and Office accessibility / WCAG 2.1 AA & PDF/UA compliance checker."""
import json
import logging
import os
import re
import subprocess
import sys
import threading
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from .access import require_document_staff
# The checks that other modules also use on their own; check_worker.py runs them.
from .check_office import OFFICE_EXTENSIONS
from .check_report import NEEDS_REVIEW as NEEDS_REVIEW
from .check_report import is_placeholder_alt as is_placeholder_alt
from .check_report import is_placeholder_title as is_placeholder_title
from .check_tags import analyze_structure as analyze_structure
from .check_tags import table_needs_headers as table_needs_headers
from .check_worker import image_only_pages as image_only_pages
from .check_worker import titles_disagree as titles_disagree
from .limits import _PDF_CHECK_SEMAPHORE, _TENANT_CHECK_LIMITER
from .verapdf import validate_pdf_with_verapdf
from ..child_process import TooMuchOutput, run_limited
from ..tenancy import get_current_tenant_slug
from ..untrusted_text import storable

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pdf", tags=["pdf"])

_MAX_CHECK_BYTES = 50 * 1024 * 1024

_WORKER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_worker.py")
_WORKER_SLOTS = threading.BoundedSemaphore(2)  # also covers upload checks, which do not take the semaphore above
_CHECK_TIMEOUT_SECONDS = 20
_CHECK_MEMORY_BYTES = 384 * 1024 * 1024
_MAX_REPORT_BYTES = 5 * 1024 * 1024
_CHECK_LIMIT_DETAIL = (
    "This PDF could not be checked because it is too complex or damaged. "
    "Export it again from the original document and retry."
)


# What each automatic check means to the person holding the file, and how to correct it, by the check's id.
# A locked file is not here: its detail says what the lock stops.
_PROBLEMS = {
    "title": "It has no title of its own. Set one in the document properties.",
    "language": "It does not say which language it is in. Set the document language.",
    "tagged": "It has no tags, the hidden structure that gives a screen reader the headings, lists and reading order. "
              "Export it again as a tagged PDF.",
    "tag_content": "Some of its text or pictures are outside the tags, so a screen reader skips them. Export it again as a tagged PDF.",
    "text": "One or more pages have no text that can be read. They may be scans. Use the original document instead.",
    "alt_text": "Some pictures have no useful description. Add alternative text to each one that says what it shows.",
    "table_headers": "Some tables have no header row. Mark the first row of each table as a header row.",
    "headings": "It has no headings, or a slide has no title. Use heading styles in a document and a title on each slide.",
    "forms": "Some form fields have no label. Add a label to each field.",
    "title_match": "Its title does not match the item you are adding it to. Make sure that it is the right file, and then correct its title.",
    "read": "It could not be opened. Save it again in the original program.",
}


# The same for a warning that the strict policy treats as a failure, where the words above would be wrong
_WARNINGS = {
    "tag_content": "It is too large to check every page. Split it into smaller files.",
    "text": "One or more pages are scans with only a stamp or a line of typed text, so a screen reader cannot read the words in "
            "the picture. Use the original document instead.",
}


def problem_in_words(check: dict[str, str]) -> str:
    """One failed check in plain words, with the page numbers its detail gives."""
    pages = re.search(r"page\(s\) (\d[\d, -]*)", check["detail"], re.I)
    text = (_WARNINGS.get(check["id"]) if check["status"] == "warn" else None) or _PROBLEMS.get(check["id"]) or check["detail"]
    return f"{text} See page {pages.group(1).strip()}." if pages else text


def plain_problems(report: dict[str, Any]) -> list[str]:
    """What failed, in plain words, for staff who are warned and not refused."""
    return list(dict.fromkeys(problem_in_words(c) for c in report.get("checks", []) if c["status"] == "fail"))


def check_any_file(data: bytes, filename: str, expected_title: str = "") -> dict[str, Any]:
    """A PDF, Word, Excel or PowerPoint file."""
    if filename.lower().endswith(tuple(OFFICE_EXTENSIONS)):
        return check_office_compliance(data, filename)
    return check_pdf_compliance(data, filename, expected_title=expected_title)


def _worker_arg(value: str) -> str:
    """Text that is safe to pass as a program argument."""
    return value.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")[:1000]


def _check_in_worker(kind: str, data: bytes, filename: str, note: str = "", expected_title: str = "") -> dict[str, Any]:
    """Read the file in a separate process with time and memory limits, so a damaged or oversized
    document cannot hold up the server.
    """
    if not _WORKER_SLOTS.acquire(timeout=_CHECK_TIMEOUT_SECONDS):
        raise HTTPException(status_code=503, detail="PDF compliance checker is busy. Please retry shortly.")
    try:
        proc = run_limited(
            [
                sys.executable, "-I", "-B", _WORKER_PATH,
                str(_CHECK_TIMEOUT_SECONDS), str(_CHECK_MEMORY_BYTES),
                kind, _worker_arg(filename), _worker_arg(note), _worker_arg(expected_title),
            ],
            data,
            seconds=_CHECK_TIMEOUT_SECONDS,
            most_bytes=_MAX_REPORT_BYTES,
            env={k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH", "LANG") if k in os.environ},
        )
    except (subprocess.TimeoutExpired, TooMuchOutput) as exc:
        logger.warning("PDF check stopped: %s", type(exc).__name__)
        raise HTTPException(status_code=422, detail=_CHECK_LIMIT_DETAIL) from exc
    finally:
        _WORKER_SLOTS.release()
    try:
        result = json.loads(proc.stdout) if proc.returncode == 0 else None
    except ValueError:
        result = None
    if not isinstance(result, dict):
        logger.warning("PDF check failed (exit %s): %s", proc.returncode, proc.stderr[-500:].decode("utf-8", "replace"))
        raise HTTPException(status_code=422, detail=_CHECK_LIMIT_DETAIL)
    if "report" not in result:
        logger.warning("Unable to parse uploaded PDF: %s", result.get("unreadable"))
        raise HTTPException(status_code=400, detail="Unable to parse PDF document")
    return storable(result["report"])


def check_pdf_compliance(
    pdf_bytes: bytes, filename: str = "", context_note: str = "", expected_title: str = ""
) -> dict[str, Any]:
    """Run automatic accessibility checks. Passing them is not conformance: a person still has to review."""
    if not pdf_bytes or not pdf_bytes.lstrip()[:8].startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File is not a valid PDF document")
    return _check_in_worker("pdf", pdf_bytes, filename or "document.pdf", context_note, expected_title)


def check_office_compliance(raw: bytes, filename: str = "") -> dict[str, Any]:
    """Automatic checks for Word, Excel and PowerPoint files: title, language, headings, alt text, table headers."""
    return _check_in_worker("office", raw, filename)


@router.post("/check")
async def check_uploaded_pdf(
    file: UploadFile = File(...),
    _: dict = Depends(require_document_staff),
    expected_title: str = Form("", max_length=500),
):
    """Check a file. ``expected_title`` is the name of the record it is meant for, to notice a file that belongs to another."""
    data = await file.read(_MAX_CHECK_BYTES + 1)
    # audit-exempt: stateless uploaded-PDF compliance check
    if len(data) > _MAX_CHECK_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds 50 MB limit")
    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_CHECK_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF compliance checks for this organization. Please retry shortly.")
    try:
        if not _PDF_CHECK_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="Too many concurrent PDF compliance checks. Please retry shortly.")
        try:
            name = file.filename or "uploaded.pdf"
            if name.lower().endswith(tuple(OFFICE_EXTENSIONS)):
                report = await run_in_threadpool(check_office_compliance, data, name)
            else:
                report = await run_in_threadpool(check_pdf_compliance, data, name, expected_title=expected_title)
            return {**report, "problems": plain_problems(report)}
        finally:
            _PDF_CHECK_SEMAPHORE.release()
    finally:
        _TENANT_CHECK_LIMITER.release(tenant_slug)



@router.post("/verapdf")
async def validate_uploaded_pdf_verapdf(
    file: UploadFile = File(...),
    _: dict = Depends(require_document_staff),
):
    """Run deep PDF/UA-1 structural validation via veraPDF when installed."""
    # audit-exempt: stateless uploaded-PDF veraPDF validation
    data = await file.read(_MAX_CHECK_BYTES + 1)
    if len(data) > _MAX_CHECK_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds 50 MB limit")
    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_CHECK_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=429, detail="Too many concurrent PDF checks for this organization. Please retry shortly.")
    try:
        if not _PDF_CHECK_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="Too many concurrent PDF checks. Please retry shortly.")
        try:
            return await run_in_threadpool(validate_pdf_with_verapdf, data)
        finally:
            _PDF_CHECK_SEMAPHORE.release()
    finally:
        _TENANT_CHECK_LIMITER.release(tenant_slug)
