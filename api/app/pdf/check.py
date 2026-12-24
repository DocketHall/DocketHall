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
import subprocess
import sys
import threading
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from .access import require_document_staff
# The checks that other modules also use on their own; see check_worker.py.
from .check_worker import (  # noqa: F401
    NEEDS_REVIEW,
    OFFICE_EXTENSIONS,
    analyze_structure,
    image_only_pages,
    is_placeholder_alt,
    is_placeholder_title,
    table_needs_headers,
    titles_disagree,
)
from .limits import _PDF_CHECK_SEMAPHORE, _TENANT_CHECK_LIMITER
from ..tenancy import get_current_tenant_slug
from ..untrusted_text import storable

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pdf", tags=["pdf"])

_MAX_CHECK_BYTES = 50 * 1024 * 1024

_WORKER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_worker.py")
_WORKER_SLOTS = threading.BoundedSemaphore(2)  # also covers upload checks, which do not take the semaphore above
_CHECK_TIMEOUT_SECONDS = 20
_CHECK_MEMORY_BYTES = 384 * 1024 * 1024
_CHECK_LIMIT_DETAIL = (
    "This PDF could not be checked because it is too complex or damaged. "
    "Export it again from the original document and retry."
)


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
        proc = subprocess.run(  # noqa: S603
            [
                sys.executable, "-I", "-B", _WORKER_PATH,
                str(_CHECK_TIMEOUT_SECONDS), str(_CHECK_MEMORY_BYTES),
                kind, _worker_arg(filename), _worker_arg(note), _worker_arg(expected_title),
            ],
            input=data,
            capture_output=True,
            timeout=_CHECK_TIMEOUT_SECONDS,
            check=False,
            cwd="/",
            env={k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH", "LANG") if k in os.environ},
        )
    except subprocess.TimeoutExpired as exc:
        logger.warning("PDF check stopped after %ss", _CHECK_TIMEOUT_SECONDS)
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
            return await run_in_threadpool(check_pdf_compliance, data, file.filename or "uploaded.pdf", expected_title=expected_title)
        finally:
            _PDF_CHECK_SEMAPHORE.release()
    finally:
        _TENANT_CHECK_LIMITER.release(tenant_slug)


from .verapdf import validate_pdf_with_verapdf  # noqa: E402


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
