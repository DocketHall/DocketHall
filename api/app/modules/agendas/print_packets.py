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
from ...registry import require_public_card_enabled
from .finality import is_council_finalized
from .helpers import get_agenda_viewer_user, load_agenda, load_preferences
from .packet_merge import merge_packet_with_attachments


def register_print_packet_routes(
    router: APIRouter,
    *,
    get_or_render_packet_bytes: Callable[..., bytes],
    fetch_storage_bytes: Callable[[str], bytes],
    or_please_wait: Callable[[Request, Callable[[], Response]], Response],
) -> None:
    def _build_print_packet_response(
        agenda: dict,
        prefs: dict,
        agenda_id: int,
        download: bool,
        *,
        public: bool = False,
    ) -> Response:
        base_bytes = get_or_render_packet_bytes(agenda, prefs, summary=False, public=public)
        merged = merge_packet_with_attachments(base_bytes, agenda, fetch_storage_bytes)
        filename = named_for(agenda.get("title") or f"agenda-{agenda_id}", "Print Packet")
        disposition = "attachment" if download else "inline"
        return Response(
            content=merged,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'{disposition}; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "public, max-age=60" if public else "private, no-store",
            },
        )

    @router.get("/public/{agenda_id}/packet-print.pdf", dependencies=[Depends(require_public_card_enabled("agendas"))])
    def generate_public_print_packet_pdf(
        request: Request,
        agenda_id: int,
        download: bool = False,
    ):
        with pool.connection() as conn:
            agenda = load_agenda(conn, agenda_id)
            if not agenda:
                raise HTTPException(status_code=404, detail="Agenda not found")
            if not is_council_finalized(conn, agenda_id):
                raise HTTPException(status_code=403, detail="Access restricted to finalized agendas")
            prefs = load_preferences(conn)
        return or_please_wait(
            request,
            lambda: _build_print_packet_response(agenda, prefs, agenda_id, download, public=True),
        )

    @router.get("/{agenda_id}/packet-print.pdf")
    def generate_print_packet_pdf(
        request: Request,
        agenda_id: int,
        download: bool = False,
        user: dict = Depends(get_agenda_viewer_user),
    ):
        with pool.connection() as conn:
            agenda = load_agenda(conn, agenda_id)
            if not agenda:
                raise HTTPException(status_code=404, detail="Agenda not found")
            if not has_permission(user, "agendas.manage") and not is_council_finalized(conn, agenda_id):
                raise HTTPException(
                    status_code=403, detail="Access restricted to finalized agendas"
                )
            prefs = load_preferences(conn)
        return or_please_wait(
            request,
            lambda: _build_print_packet_response(agenda, prefs, agenda_id, download, public=False),
        )
