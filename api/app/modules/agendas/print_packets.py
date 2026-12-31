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

"""Routes that serve a single merged PDF packet with every attached PDF for printing."""
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from ...auth.roles import has_permission
from ...db import pool
from ...pdf.file_names import named_for
from ...pdf_accessibility.exemptions import moved_to_archive
from ...registry import require_public_card_enabled
from ...storage import StoredFile
from .agenda_pdf.packet_and_minutes import meeting_title
from .finality import is_council_finalized
from .helpers import get_agenda_viewer_user, load_agenda, load_preferences
from .packet_merge import merge_packet_with_attachments
from .schema import _SAFE_NAME_RE


def _without_docs(agenda: dict, skip_ids: set[int]) -> dict:
    """Shallow copy of `agenda` omitting `skip_ids`, so the cache key reflects excluded attachments."""
    if not skip_ids:
        return agenda
    return {
        **agenda,
        "items": [
            {**it, "documents": [d for d in (it.get("documents") or []) if d.get("id") not in skip_ids]}
            for it in (agenda.get("items") or [])
        ],
    }


def _print_packet_headers(agenda: dict, agenda_id: int, download: bool, public: bool) -> dict[str, str]:
    safe_title = _SAFE_NAME_RE.sub("_", agenda["title"]).strip("._") or f"agenda_{agenda_id}"
    disp = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": named_for(meeting_title(agenda, "Print Packet"), f"{safe_title}_print_packet", disp),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=60" if public else "private, no-store",
    }
    if public:
        headers["Vary"] = "Host"
    return headers


def _archived_pdf_ids(agenda: dict) -> set[int]:
    return {
        d["id"]
        for it in (agenda.get("items") or [])
        for d in (it.get("documents") or [])
        if d.get("doc_type") == "PDF" and moved_to_archive("agenda_document", d["id"]) is not None
    }


def _load_print_agenda(agenda_id: int, *, require_final: bool) -> tuple[dict, dict]:
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if require_final and not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=403, detail="Access restricted to published agendas")
        return agenda, load_preferences(conn)


def register_print_packet_routes(
    router: APIRouter,
    *,
    build_packet_pdf: Callable[..., bytes],
    as_printed: Callable[[dict], dict],
    fetch_storage_bytes: Callable[[str], bytes],
    or_please_wait: Callable[[Request, Callable[[], Response]], Response],
    stored_pdf: Callable[[dict, dict, str], StoredFile | None],
    cached_or_rendered_pdf: Callable[..., bytes],
    pdf_response: Callable[[StoredFile | None, bytes, dict[str, str]], Response],
    open_file: Callable[[str], StoredFile],
) -> None:
    def _build_print_packet_response(
        agenda: dict,
        prefs: dict,
        agenda_id: int,
        download: bool,
        *,
        public: bool = False,
    ) -> Response:
        headers = _print_packet_headers(agenda, agenda_id, download, public)
        uploaded_key = (agenda.get("uploaded_packet_key") or "").strip()
        if uploaded_key:
            # An uploaded packet replaces the assembled one (and may omit/redact attachments); never merge raw docs onto it.
            return pdf_response(open_file(uploaded_key), b"", headers)

        archived_ids = _archived_pdf_ids(agenda) if public else set()
        cache_agenda = as_printed(_without_docs(agenda, archived_ids))
        kind = "packet_print_public" if public else "packet_print"
        stored = stored_pdf(cache_agenda, prefs, kind)
        made = b""
        if stored is None:
            def _render() -> bytes:
                base = build_packet_pdf(
                    as_printed(agenda), fetch_storage_bytes,
                    include_item_cover_sheets=prefs["include_item_cover_sheets"],
                    include_page_numbers=prefs["include_page_numbers"],
                    preferences=prefs, summary_only=False, for_print=True, skip_print_doc_ids=archived_ids,
                )
                return merge_packet_with_attachments(base, agenda, fetch_storage_bytes, skip_doc_ids=archived_ids)

            made = cached_or_rendered_pdf(cache_agenda, prefs, kind, _render, public)
            stored = stored_pdf(cache_agenda, prefs, kind)
        return pdf_response(stored, made, headers)

    @router.get("/public/{agenda_id}/packet-print.pdf", dependencies=[Depends(require_public_card_enabled("agendas"))], response_class=Response)
    def generate_public_print_packet_pdf(
        request: Request,
        agenda_id: int,
        download: bool = False,
    ):
        agenda, prefs = _load_print_agenda(agenda_id, require_final=True)
        if agenda.get("uploaded_packet_key") and (moved := moved_to_archive("agenda_packet", agenda_id)):
            return moved
        return or_please_wait(
            request,
            lambda: _build_print_packet_response(agenda, prefs, agenda_id, download, public=True),
        )

    @router.get("/{agenda_id}/packet-print.pdf", response_class=Response)
    def generate_print_packet_pdf(
        request: Request,
        agenda_id: int,
        download: bool = False,
        user: dict = Depends(get_agenda_viewer_user),
    ):
        agenda, prefs = _load_print_agenda(agenda_id, require_final=not has_permission(user, "agendas.manage"))
        return or_please_wait(
            request,
            lambda: _build_print_packet_response(agenda, prefs, agenda_id, download, public=False),
        )
