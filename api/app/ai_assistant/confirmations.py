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

"""Changes the assistant proposes: each is signed for the person who asked, and runs once, when they confirm it."""

import hashlib
import hmac
import json
import logging
import secrets
import time
from typing import Any

from fastapi import HTTPException

from ..ask_first import AskFirst
from ..audit import record_audit
from ..auth.platform_support import platform_signing_key
from ..tenancy import get_current_tenant_slug
from . import queries
from .action_text import describe_action_values
from .catalog import find_tool
from .executor import execute_tool
from .models import AiPendingActionIn
from .proposals import action_details, resolve_action
from ..words import counted

logger = logging.getLogger(__name__)

_AI_CONFIRM_TTL_SEC = 900


def _ai_confirm_payload(tool: str, args: dict[str, Any], user: dict, exp: int, jti: str) -> str:
    slug = (get_current_tenant_slug() or "default").strip().lower()
    uid = str(user.get("id", ""))
    uname = str(user.get("username", ""))
    canonical_args = json.dumps(args or {}, sort_keys=True, separators=(",", ":"))
    return f"aic.{slug}.{uid}.{uname}.{exp}.{jti}.{tool}.{canonical_args}"


def sign_action(tool: str, args: dict[str, Any], user: dict) -> str:
    exp = int(time.time()) + _AI_CONFIRM_TTL_SEC
    jti = secrets.token_urlsafe(16)
    payload = _ai_confirm_payload(tool, args, user, exp, jti)
    sig = hmac.new(platform_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{exp}.{jti}.{sig}"


def verify_action(
    tool: str, args: dict[str, Any], token: str, user: dict
) -> tuple[int, str] | None:
    if not token:
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    exp_str, jti, sig = parts
    if not jti or len(jti) > 64 or not sig:
        return None
    try:
        exp = int(exp_str)
    except ValueError:
        return None
    if exp < int(time.time()):
        return None
    payload = _ai_confirm_payload(tool, args, user, exp, jti)
    expected = hmac.new(platform_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return (exp, jti)


def describe_proposed_action(name: str, args: dict) -> str:
    """Describe a proposed write action, including every value that will be saved."""
    title = _proposed_action_title(name, args)
    values = describe_action_values(args)
    return f"{title} — {values}" if values else title


def _proposed_action_title(name: str, args: dict) -> str:
    found = find_tool(name)
    title = found[1].title if found else None
    return title(args or {}) if title else f"Execute {name}"


def propose_action(name: str, args: dict, user: dict, pending_actions: list[dict]) -> dict:
    """Queue a write action for the user to confirm, and return what the model is told about it."""
    try:
        final_args, record, visibility = resolve_action(name, args, pending_actions)
    except HTTPException as exc:
        return {"ok": False, "error": str(exc.detail)}
    except (TypeError, ValueError):
        return {"ok": False, "error": f"Invalid arguments for {name}"}
    title = _proposed_action_title(name, final_args)
    if record:
        title = f"{title} (currently '{record}')"
    pending_actions.append({
        "tool": name,
        "args": final_args,
        "summary": describe_proposed_action(name, final_args),
        "title": title,
        "visibility": visibility,
        "details": action_details(final_args),
        "confirm_token": sign_action(name, final_args, user),
    })
    return {"ok": True, "status": "pending_confirmation", "proposed": title, "visibility": visibility}


def _verified(pending: list[AiPendingActionIn], user: dict) -> list[tuple[int, str]]:
    """When each confirmation expires, and its id. Refuses all of them if one is not valid."""
    verified: list[tuple[int, str]] = []
    seen_jtis: set[str] = set()
    for item in pending:
        parsed = verify_action(item.tool, item.args, item.confirm_token, user)
        if parsed is None:
            raise HTTPException(
                status_code=403,
                detail="Invalid or expired confirmation token. Please re-run the AI command to review and confirm the action.",
            )
        _, jti = parsed
        if jti in seen_jtis:
            raise HTTPException(
                status_code=409,
                detail="Duplicate confirmation token in request. Please re-run the AI command to confirm again.",
            )
        seen_jtis.add(jti)
        verified.append(parsed)
    return verified


def run_confirmed_actions(pending: list[AiPendingActionIn], user: dict) -> dict:
    """Do what the person confirmed. A question the screens ask first (`ask_first`) is asked here too, of one action at a time."""
    verified = _verified(pending, user)
    queries.use_confirmations(verified)
    actions: list[dict] = []
    errors: list[str] = []
    for item in pending:
        try:
            result_obj, action_card = execute_tool(item.tool, item.args, user)
            if not result_obj.get("ok"):
                errors.append(result_obj.get("error") or f"Failed: {item.tool}")
            elif action_card:
                actions.append(action_card)
        except AskFirst as question:
            if len(pending) == 1:
                queries.release_confirmation(verified[0][1])
                raise
            errors.append(str(question.detail))
        except Exception:
            logger.warning("AI confirmed action '%s' failed", item.tool, exc_info=True)
            errors.append(f"Action '{item.tool}' failed")
    parts = []
    if actions:
        parts.append("Done: " + "; ".join(a["summary"] for a in actions))
    if errors:
        parts.append("Errors: " + "; ".join(errors))
    record_audit(user["username"], "ai.confirm", "ai_action", "", f"Confirmed {counted(len(actions), 'action')}, {counted(len(errors), 'error')}")
    return {"reply": "\n".join(parts) or "No changes made.", "actions": actions}
