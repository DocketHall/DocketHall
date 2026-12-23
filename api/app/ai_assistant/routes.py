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
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..audit import record_audit
from ..auth.sessions import require_permission, require_recent_reauth
from ..db import pool
from ..registry import is_feature_enabled, is_module_enabled
from ..rows import Conn, returned_row
from . import streaming
from .access import require_ai_module_enabled, require_ai_user
from .catalog import PUBLIC_USER
from .confirmations import run_confirmed_actions
from .conversation import NO_ANSWER, run_command
from .models import AiCommandIn, AiConfirmIn, PublicAiStatusOut
from .providers import load_gemini_config, load_gemini_settings
from .question_limit import check_public_ai_rate_limit
from .streaming import stream_answer

router = APIRouter(prefix="/api/ai", tags=["ai"])

# Confirming one of these needs a recent password check, as its screen does.
_REAUTH_ADMIN_TOOLS = frozenset({"update_user_role", "toggle_module"})


@router.get("/public/status", response_model=PublicAiStatusOut, response_model_exclude_unset=True)
def get_public_ai_status():
    enabled = is_module_enabled("ai_assistant") and is_feature_enabled("ai_assistant", "public_front_page")
    if not enabled:
        return {"enabled": False, "configured": False}
    key, _, _, _ = load_gemini_settings()
    return {"enabled": True, "configured": bool(key)}


@router.post("/public/command/stream")
async def stream_public_ai_command(body: AiCommandIn, request: Request):
    if not is_module_enabled("ai_assistant") or not is_feature_enabled("ai_assistant", "public_front_page"):
        raise HTTPException(status_code=403, detail="Public AI Assistant is not enabled")
    check_public_ai_rate_limit(request)
    history = [{"role": h.role, "text": h.text} for h in body.history]
    ctx = body.page_context.model_dump() if body.page_context else None
    return stream_answer(body.prompt.strip(), history, PUBLIC_USER, ctx, public_mode=True)


@router.post("/command/stream")
async def stream_ai_command(body: AiCommandIn, user: dict = Depends(require_ai_user)):
    # audit-exempt: conversation.run_command calls record_audit()
    require_ai_module_enabled()
    history = [{"role": h.role, "text": h.text} for h in body.history]
    ctx = body.page_context.model_dump() if body.page_context else None
    return stream_answer(body.prompt.strip(), history, user, ctx)


@router.post("/confirm")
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


class PermitEvaluateIn(BaseModel):
    check_type: str = Field(..., max_length=32, pattern="^(completeness|code_check)$")


def _permit_last_modified(conn: Conn, permit_id: int):
    row = conn.execute(
        "SELECT GREATEST("
        "  p.updated_at, "
        "  COALESCE((SELECT MAX(d.created_at) FROM permit_documents d WHERE d.permit_id = p.id), p.updated_at)"
        ") FROM permits p WHERE p.id = %s",
        (permit_id,),
    ).fetchone()
    return row[0] if row else None


@router.get("/permits/{permit_id}/reviews")
def list_permit_ai_reviews(permit_id: int, _: dict = Depends(require_permission("permits.manage"))):
    if not is_module_enabled("ai_assistant"):
        return {
            "enabled": False,
            "configured": False,
            "checks": {"completeness": False, "code_check": False},
            "reviews": [],
            "up_to_date": {"completeness": False, "code_check": False},
        }
    comp_enabled = is_feature_enabled("ai_assistant", "permit_completeness_check")
    code_enabled = is_feature_enabled("ai_assistant", "permit_code_check")
    key = load_gemini_config()[0]
    with pool.connection() as conn:
        last_mod = _permit_last_modified(conn, permit_id)
        rows = conn.execute(
            "SELECT id, check_type, model, report, created_by, created_at "
            "FROM permit_ai_reviews WHERE permit_id = %s ORDER BY id DESC LIMIT 20",
            (permit_id,),
        ).fetchall()
    up_to_date = {"completeness": False, "code_check": False}
    reviews = []
    for r in rows:
        ctype, created_at = r["check_type"], r["created_at"]
        is_current = bool(last_mod and created_at and created_at >= last_mod)
        if ctype in up_to_date and not up_to_date[ctype] and is_current:
            up_to_date[ctype] = True
        reviews.append({
            "id": r["id"],
            "check_type": ctype,
            "model": r["model"],
            "report": r["report"],
            "created_by": r["created_by"],
            "created_at": created_at.isoformat() if created_at else "",
            "is_current": is_current,
        })
    return {
        "enabled": True,
        "configured": bool(key),
        "checks": {"completeness": comp_enabled, "code_check": code_enabled},
        "reviews": reviews,
        "up_to_date": up_to_date,
    }


def _run_and_save_permit_evaluation(permit_id: int, check_type: str, user: dict) -> dict:
    with pool.connection() as conn:
        p = conn.execute(
            "SELECT permit_number FROM permits WHERE id = %s",
            (permit_id,),
        ).fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Permit not found")
        last_mod = _permit_last_modified(conn, permit_id)
        latest = conn.execute(
            "SELECT id, model, report, created_by, created_at "
            "FROM permit_ai_reviews WHERE permit_id = %s AND check_type = %s ORDER BY id DESC LIMIT 1",
            (permit_id, check_type),
        ).fetchone()
        if latest and last_mod and latest["created_at"] and latest["created_at"] >= last_mod:
            return {
                "cached": True,
                "message": "Permit has not changed since the last check.",
                "review": {
                    "id": latest["id"],
                    "check_type": check_type,
                    "model": latest["model"],
                    "report": latest["report"],
                    "created_by": latest["created_by"],
                    "created_at": latest["created_at"].isoformat(),
                    "is_current": True,
                },
            }
    # Only the number goes in the prompt. What the applicant wrote reaches the model through
    # get_permit_details, which marks it as untrusted.
    pnum = p["permit_number"]
    doc_reading_enabled = is_feature_enabled("ai_assistant", "permit_document_reading")
    doc_clause = (
        " If the permit has attached documents, call read_permit_document to inspect their extracted text."
        if doc_reading_enabled
        else ""
    )
    if check_type == "completeness":
        prompt = (
            f"Evaluate permit {pnum} for application completeness against the Municipal City Code: "
            "use get_permit_details and search_city_code to list every required item, document, fee, and form field, "
            "what is currently provided, and what is missing." + doc_clause
        )
    else:
        prompt = (
            f"Evaluate permit {pnum} substantively against the Municipal City Code "
            "(regardless of whether the application is complete or incomplete): use get_permit_details and "
            "search_city_code to check zoning, setbacks, lot/impervious coverage, use rules, and approval standards, "
            "and identify any compliance issues, required variances, or conditions." + doc_clause
        )
    allowed_eval_tools = {"get_permit_details", "search_city_code", "get_city_code_section"}
    if doc_reading_enabled:
        allowed_eval_tools.add("read_permit_document")
    res = run_command(
        prompt,
        [],
        user,
        allowed_tools=allowed_eval_tools,
    )
    report = (res.get("reply") or "").strip()
    if not report or report == NO_ANSWER:
        raise HTTPException(status_code=502, detail="AI returned an empty evaluation. Please try again.")
    _, model, _ = load_gemini_config()
    with pool.connection() as conn:
        row = returned_row(conn.execute(
            "INSERT INTO permit_ai_reviews (permit_id, check_type, model, report, created_by) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id, created_at",
            (permit_id, check_type, model, report, user["username"]),
        ))
    record_audit(user["username"], "ai.permit_evaluate", "permit", pnum, f"{pnum} ({check_type})")
    return {
        "review": {
            "id": row["id"],
            "check_type": check_type,
            "model": model,
            "report": report,
            "created_by": user["username"],
            "created_at": row["created_at"].isoformat() if row["created_at"] else "",
        }
    }


@router.post("/permits/{permit_id}/evaluate")
async def evaluate_permit_ai(
    permit_id: int,
    body: PermitEvaluateIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: AI evaluation stored in permit_ai_reviews
    require_ai_module_enabled()
    feature_key = "permit_completeness_check" if body.check_type == "completeness" else "permit_code_check"
    if not is_feature_enabled("ai_assistant", feature_key):
        raise HTTPException(
            status_code=403,
            detail=f"{'Completeness Check' if body.check_type == 'completeness' else 'City Code Check'} is disabled in Modules -> Ask City Hall (AI).",
        )
    if not streaming.STAFF_PLACES.acquire(blocking=False):
        raise HTTPException(status_code=429, detail="Too many concurrent AI requests. Please try again shortly.")
    try:
        return await run_in_threadpool(_run_and_save_permit_evaluation, permit_id, body.check_type, user)
    finally:
        streaming.STAFF_PLACES.release()
