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

"""City Code endpoints: reading the code and its PDFs, and changing chapters, sections and pictures.

Each checks the request and the permission. The rules are in ``tree``, ``code_pdfs``, ``pictures`` and
``services``, and the SQL in ``queries``. Importing is in ``bulk_import``, ``bulk_workers``, ``bulk_actions`` and
``url_discovery``, and what is done with the text of one section in ``section_text``.
"""
from __future__ import annotations

import logging


from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response

from ...answers.paging import Search
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import current_user, require_permission
from ...db import pool
from ...pdf_accessibility.exemptions import moved_to_archive
from ...registry import is_public_card_enabled, require_public_card_enabled
from ...storage import WEB_PICTURE, read_upload, safe_inline_media_type, StoredFile, StoredFileResponse
from . import bulk_actions, bulk_import, bulk_workers, code_pdfs, pictures, queries, section_text, services, url_discovery
from .models import ChapterIn, ChapterPatch, CodeOut, SectionIn, SectionPatch
from .public_copy import public_code_json
from .published import ancestors_published
from .schema import _SAFE_FILENAME_RE
from .services import add_chapter, add_section, edit_section
from .tree import load_tree
from ...pdf.file_names import named_for, named_for_title
from ...answers import DeletedOut
from .staff_answers import CodeAdminOut, CodeSectionAddedOut, SavedChapterOut, SavedCodeSectionOut, SectionImageOut

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/codification", tags=["codification"])


def _manages_code(request: Request) -> bool:
    user = current_user(request)
    return user is not None and has_permission(user, "codification.manage")


# ------------------------------------------------------------------ public endpoints
@router.get("/public", dependencies=[Depends(require_public_card_enabled("codification"))], response_model=CodeOut, response_model_exclude_unset=True)
def get_public_code(q: Search = ""):
    if not q.strip():
        return Response(content=public_code_json(), media_type="application/json")
    with pool.connection() as conn:
        return {"chapters": load_tree(conn, published_only=True, q=q)}


@router.get("/public/full.pdf", dependencies=[Depends(require_public_card_enabled("codification"))], response_class=Response)
def get_full_code_pdf(download: bool = False):
    """Compile all published City Code chapters and hierarchical sections into a single PDF."""
    title, pdf = code_pdfs.full_code_pdf()
    headers = {
        "Content-Disposition": named_for(title, "Municipal_City_Code", "attachment" if download else "inline"),
        "X-Content-Type-Options": "nosniff",
    }
    if isinstance(pdf, StoredFile):
        return StoredFileResponse(pdf, media_type="application/pdf", headers=headers)
    return Response(content=pdf, media_type="application/pdf", headers=headers)


@router.get("/sections/{section_id}/pdf", response_class=Response)
def get_section_pdf(section_id: int, request: Request):
    """Section PDF: open to everyone once published, and to code managers while it is a draft."""
    section = code_pdfs.find_section(section_id, lambda: _manages_code(request))
    uploaded, made, disposition = None, b"", "inline"
    if section.is_public and section.row["object_key"] and (moved := moved_to_archive("codification", section_id)):
        return moved
    if section.row["object_key"]:
        uploaded = code_pdfs.open_uploaded_pdf(section.row["object_key"])
        media_type, disposition = safe_inline_media_type(uploaded.head, "application/pdf")
    elif link := code_pdfs.trusted_link(section, request):
        return RedirectResponse(url=link, status_code=302)
    else:
        made = code_pdfs.section_pdf(section)
    name = _SAFE_FILENAME_RE.sub("_", str(section.row["section_number"] or "section")).strip("._") or "section"
    headers = {
        # An uploaded PDF keeps the section's number: its own title is whatever its author left in it.
        "Content-Disposition": (
            f'{disposition}; filename="Section-{name}.pdf"' if uploaded else named_for_title(made, f"Section-{name}", disposition)
        ),
        "X-Content-Type-Options": "nosniff",
        **({} if section.is_public else {"Cache-Control": "private, no-store"}),
    }
    if uploaded:
        return StoredFileResponse(uploaded, media_type=media_type, headers=headers)
    return Response(content=made, media_type="application/pdf", headers=headers)


# ------------------------------------------------------------------ staff endpoints
@router.get("/admin", response_model=CodeAdminOut, response_model_exclude_unset=True)
def get_admin_code(q: Search = "", _: dict = Depends(require_permission("codification.manage"))):
    with pool.connection() as conn:
        return {"chapters": load_tree(conn, published_only=False, q=q)}


@router.post("/chapters", status_code=201, response_model=SavedChapterOut, response_model_exclude_unset=True)
def create_chapter(body: ChapterIn, user: dict = Depends(require_permission("codification.manage"))):
    # audit-exempt: add_chapter calls record_audit()
    return add_chapter(body, user)


@router.patch("/chapters/{chapter_id}", response_model=SavedChapterOut, response_model_exclude_unset=True)
def update_chapter(chapter_id: int, body: ChapterPatch, user: dict = Depends(require_permission("codification.manage"))):
    require_not_demo_mode("Updating code chapters")
    # audit-exempt: change_chapter calls record_audit()
    return services.change_chapter(chapter_id, body, user["username"])


@router.delete("/chapters/{chapter_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_chapter(chapter_id: int, user: dict = Depends(require_permission("codification.manage"))):
    require_not_demo_mode("Deleting code chapters")
    # audit-exempt: remove_chapter calls record_audit()
    services.remove_chapter(chapter_id, user["username"])
    return {"deleted": True, "id": chapter_id}


@router.post("/sections", status_code=201, response_model=CodeSectionAddedOut, response_model_exclude_unset=True)
def create_section(body: SectionIn, user: dict = Depends(require_permission("codification.manage"))):
    # audit-exempt: add_section calls record_audit()
    return add_section(body, user)


@router.patch("/sections/{section_id}", response_model=SavedCodeSectionOut, response_model_exclude_unset=True)
def update_section(section_id: int, body: SectionPatch, user: dict = Depends(require_permission("codification.manage"))):
    # audit-exempt: edit_section calls record_audit()
    return edit_section(section_id, body, user)


@router.delete("/sections/{section_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_section(section_id: int, user: dict = Depends(require_permission("codification.manage"))):
    require_not_demo_mode("Deleting code sections")
    # audit-exempt: remove_section calls record_audit()
    services.remove_section(section_id, user["username"])
    return {"deleted": True, "id": section_id}


@router.post("/sections/{section_id}/images", response_model=SectionImageOut, response_model_exclude_unset=True)
async def upload_section_image(
    section_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("codification.manage")),
):
    """Upload a PNG, JPEG, GIF, or WEBP image for embedding in a City Code section."""
    # audit-exempt: store_picture calls record_audit()
    require_not_demo_mode("Uploading code section images")
    data = await read_upload(file, WEB_PICTURE)
    return await run_in_threadpool(pictures.store_picture, section_id, data, user)


@router.get("/images/{section_id}/{filename}", response_class=Response)
def serve_section_image(section_id: int, filename: str, request: Request):
    """Serve an uploaded City Code section image (public if section is published, or for managers)."""
    ext = pictures.file_extension(filename)
    if not ext:
        raise HTTPException(status_code=404, detail="Image not found")
    with pool.connection() as conn:
        row = queries.published_flags(conn, section_id)
        if not row:
            raise HTTPException(status_code=404, detail="Image not found")
        published = bool(row["is_published"] and row["chapter_published"]) and ancestors_published(conn, section_id)
    is_public = published and is_public_card_enabled("codification")
    if not is_public and not _manages_code(request):
        raise HTTPException(status_code=404, detail="Image not found")
    try:
        stored = pictures.open_picture(section_id, filename)
    except Exception as exc:
        logger.warning("Could not read a stored picture", exc_info=True)
        raise HTTPException(status_code=404, detail="Image not found") from exc
    return StoredFileResponse(
        stored,
        media_type=pictures.MEDIA_TYPES[ext],
        headers={"Cache-Control": "public, max-age=86400" if is_public else "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


router.include_router(url_discovery.router)
router.include_router(section_text.router)
router.include_router(bulk_import.router)
router.include_router(bulk_workers.router)
router.include_router(bulk_actions.router)
