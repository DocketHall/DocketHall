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

"""AI Assistant routes: asking it, for staff and for residents, and confirming what it proposes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.concurrency import run_in_threadpool

from ..auth.config import is_demo_mode
from ..auth.sessions import require_recent_reauth
from ..limits.rate_limit import client_rate_key, get_client_ip
from ..registry import is_feature_enabled, is_module_enabled
from .access import require_ai_module_enabled, require_ai_user
from .catalog import PUBLIC_USER
from .confirmations import run_confirmed_actions
from .models import AiCommandIn, AiConfirmIn, PublicAiStatusOut
from .providers import load_external_search_urls, load_gemini_settings
from .question_limit import check_public_ai_rate_limit, check_staff_question_limit
from .streaming import stream_answer
from .answers import ConfirmedActionsOut

router = APIRouter(prefix="/api/ai", tags=["ai"])

# Confirming one of these needs a recent password check, as its screen does.
_REAUTH_ADMIN_TOOLS = frozenset({"update_user_role", "toggle_module"})


@router.get("/public/status", response_model=PublicAiStatusOut, response_model_exclude_unset=True)
def get_public_ai_status():
    enabled = is_module_enabled("ai_assistant") and is_feature_enabled("ai_assistant", "public_front_page")
    if not enabled:
        return {"enabled": False, "configured": False, "external_search_urls": []}
    key, _, _, _ = load_gemini_settings()
    # An answer may link to these websites and to no others.
    return {"enabled": True, "configured": bool(key), "external_search_urls": [] if is_demo_mode() else load_external_search_urls()}


@router.post("/public/command/stream", response_class=StreamingResponse)
async def stream_public_ai_command(body: AiCommandIn, request: Request):
    if not is_module_enabled("ai_assistant") or not is_feature_enabled("ai_assistant", "public_front_page"):
        raise HTTPException(status_code=403, detail="Public AI Assistant is not enabled")
    check_public_ai_rate_limit(request)
    history = [{"role": h.role, "text": h.text} for h in body.history]
    ctx = body.page_context.model_dump() if body.page_context else None
    return stream_answer(body.prompt.strip(), history, PUBLIC_USER, ctx, public_mode=True, address=client_rate_key(get_client_ip(request)))


@router.post("/command/stream", response_class=StreamingResponse)
async def stream_ai_command(body: AiCommandIn, user: dict = Depends(require_ai_user)):
    # audit-exempt: conversation.run_command calls record_audit()
    require_ai_module_enabled()
    check_staff_question_limit(user)
    history = [{"role": h.role, "text": h.text} for h in body.history]
    ctx = body.page_context.model_dump() if body.page_context else None
    return stream_answer(body.prompt.strip(), history, user, ctx)


@router.post("/confirm", response_model=ConfirmedActionsOut, response_model_exclude_unset=True)
async def confirm_ai_actions(
    body: AiConfirmIn,
    request: Request,
    user: dict = Depends(require_ai_user),
):
    # audit-exempt: confirmations.run_confirmed_actions calls record_audit()
    require_ai_module_enabled()
    if any(a.tool in _REAUTH_ADMIN_TOOLS for a in body.pending_actions):
        require_recent_reauth(request)
    return await run_in_threadpool(run_confirmed_actions, body.pending_actions, user)
