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

"""FastAPI routes for the experimental stateless MCP server."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from ..ai_assistant.access import require_ai_module_enabled
from ..ai_assistant.streaming import Places
from ..saving.ask_first import without_confirmations
from ..audit import mark_request_auth_note
from ..auth.config import require_not_demo_mode
from ..auth.tokens import authenticate_token, extract_bearer_token, tokens_enabled
from .protocol import PARSE_ERROR, handle_jsonrpc_message, jsonrpc_error

router = APIRouter(prefix="/api/mcp", tags=["mcp"])

# Each call holds one of the server's 40 request threads until its tool has finished.
MCP_PLACES = Places(8, a_city=4)


def _require_mcp_user(request: Request) -> dict:
    require_not_demo_mode("MCP server requests")
    raw_token = extract_bearer_token(request)
    if raw_token is None:
        raise HTTPException(status_code=401, detail="Personal access token required.")
    if not tokens_enabled():
        raise HTTPException(status_code=404, detail="MCP server is disabled on this server.")
    user = authenticate_token(request, raw_token, enforce_http_method=False)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired personal access token.")
    if not user.get("mcp_allowed"):
        raise HTTPException(status_code=403, detail="You do not have permission to use the MCP server.")
    require_ai_module_enabled()
    if prefix := user.get("token_prefix"):
        mark_request_auth_note(f"MCP PAT {prefix}…")
    return user


@router.post("")
async def mcp_endpoint(request: Request, user: dict = Depends(_require_mcp_user)):
    try:
        payload = await request.json()
    except ValueError:
        return JSONResponse(status_code=200, content=jsonrpc_error(None, PARSE_ERROR, "Parse error."))
    give_back = MCP_PLACES.take()
    if not give_back:
        raise HTTPException(
            status_code=429, detail="Too many MCP requests at once. Please try again shortly.", headers={"Retry-After": "5"}
        )
    try:
        # In a thread, because a tool may read files or wait for a website, and nobody else is answered meanwhile.
        with without_confirmations():
            response = await run_in_threadpool(handle_jsonrpc_message, payload, user)
    finally:
        give_back()
    if response is None:
        return Response(status_code=202)
    return JSONResponse(status_code=200, content=response)


@router.get("")
def mcp_get_not_allowed():
    return JSONResponse(
        status_code=405,
        headers={"Allow": "POST"},
        content={"detail": "Use POST /api/mcp for MCP JSON-RPC requests."},
    )


@router.delete("")
def mcp_delete_not_allowed():  # audit-exempt: always returns 405; stateless endpoint does not mutate sessions
    return JSONResponse(
        status_code=405,
        headers={"Allow": "POST"},
        content={"detail": "Stateless MCP endpoint does not manage sessions."},
    )
