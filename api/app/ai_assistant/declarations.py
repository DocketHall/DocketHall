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

"""AI Assistant model config, provider helpers, and Gemini tool declarations."""
from __future__ import annotations

from datetime import date, datetime, timezone
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from ..ai_tools_ext import (
    EXT_READ_ONLY_TOOLS,
    EXT_TOOL_ACCESS,
    EXT_TOOL_DECLARATIONS,
    describe_ext_action,
    execute_ext_tool,
)
from ..audit import record_audit
from ..auth import current_user, has_permission, is_demo_mode, is_managed_hosting, require_admin, require_infra_admin, require_not_demo_mode, require_permission
from ..db import pool
from ..external_search import normalize_external_urls, search_external_websites
from ..registry import is_feature_enabled, is_module_enabled

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEMO_GEMINI_MODEL = "gemini-3.5-flash-lite"
META_AI_API_URL = os.environ.get("META_AI_API_URL") or "https://api.meta.ai/v1/chat/completions"
DEFAULT_DAILY_SPEND_LIMIT_USD = 1.00
DEMO_DAILY_SPEND_LIMIT_USD = 1.00
_ALLOWED_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.8-pro",
    "muse-spark-1.2-contributor",
    "muse-spark-1.3-contributor",
)
# Conservative USD per 1M tokens: (input, output)
_MODEL_RATES_PER_M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite": (0.10, 0.40),
    "gemini-3.8-flash": (0.30, 2.50),
    "gemini-3.8-pro": (1.25, 10.00),
    "muse-spark-1.2-contributor": (0.10, 0.20),
    "muse-spark-1.3-contributor": (0.10, 0.20),
}


def _is_muse_model(model: str) -> bool:
    return (model or "").strip().startswith("muse-")
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(text: str, fallback: str = "item") -> str:
    s = _SLUG_RE.sub("-", (text or "").strip().lower()).strip("-")
    return s[:80] or fallback


def _default_daily_limit_usd() -> float:
    raw = (os.environ.get("AI_DAILY_SPEND_LIMIT_USD") or "").strip()
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return DEFAULT_DAILY_SPEND_LIMIT_USD


def _parse_daily_limit(cfg: dict) -> float:
    if isinstance(cfg, dict) and "daily_spend_limit_usd" in cfg and cfg["daily_spend_limit_usd"] is not None:
        try:
            return max(0.0, float(cfg["daily_spend_limit_usd"]))
        except (TypeError, ValueError):
            pass
    return _default_daily_limit_usd()


def _load_provider_keys() -> tuple[str, str, str, str, str, float]:
    """Return (gemini_key, gemini_source, meta_key, meta_source, model, daily_spend_limit_usd)."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT provider, enabled, api_key, config FROM core_integrations WHERE provider IN ('gemini_ai', 'meta_ai')"
        ).fetchall()
    by_prov = {r[0]: r for r in rows}
    g_row = by_prov.get("gemini_ai")
    m_row = by_prov.get("meta_ai")
    cfg = g_row[3] if g_row and isinstance(g_row[3], dict) else {}
    limit = _parse_daily_limit(cfg)
    demo = is_demo_mode()

    if g_row and g_row[1] and (g_row[2] or "").strip():
        gemini_key, gemini_source = g_row[2].strip(), "integrations"
    elif (os.environ.get("GEMINI_API_KEY") or "").strip():
        gemini_key, gemini_source = os.environ["GEMINI_API_KEY"].strip(), "env"
    else:
        gemini_key, gemini_source = "", "none"

    if m_row and m_row[1] and (m_row[2] or "").strip():
        meta_key, meta_source = m_row[2].strip(), "integrations"
    elif (os.environ.get("META_API_KEY") or "").strip():
        meta_key, meta_source = os.environ["META_API_KEY"].strip(), "env"
    else:
        meta_key, meta_source = "", "none"

    if demo:
        model = DEMO_GEMINI_MODEL
        limit = DEMO_DAILY_SPEND_LIMIT_USD
    else:
        raw_model = (cfg.get("model") or os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
        model = raw_model if raw_model in _ALLOWED_MODELS else DEFAULT_GEMINI_MODEL

    return gemini_key, gemini_source, meta_key, meta_source, model, limit


def _load_gemini_settings() -> tuple[str, str, str, float]:
    """Return (active_api_key, model, active_source, daily_spend_limit_usd)."""
    g_key, g_src, m_key, m_src, model, limit = _load_provider_keys()
    if _is_muse_model(model):
        return m_key, model, m_src, limit
    return g_key, model, g_src, limit


def _load_gemini_config() -> tuple[str, str, str]:
    """Return (api_key, model, source)."""
    key, model, source, _ = _load_gemini_settings()
    return key, model, source


def _load_external_search_urls() -> list[str]:
    """Return configured external website URLs from Gemini AI integration config."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT config FROM core_integrations WHERE provider = 'gemini_ai'"
        ).fetchone()
    cfg = row[0] if row and isinstance(row[0], dict) else {}
    raw = cfg.get("external_search_urls")
    if not isinstance(raw, list):
        return []
    return [str(u).strip() for u in raw if str(u or "").strip()]


def _estimate_call_cost_usd(model: str, prompt_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = _MODEL_RATES_PER_M.get(model, (0.30, 2.50))
    return (max(0, prompt_tokens) * in_rate + max(0, output_tokens) * out_rate) / 1_000_000.0


def _ensure_ai_daily_usage_table(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_daily_usage (
            usage_date DATE PRIMARY KEY,
            prompt_tokens BIGINT NOT NULL DEFAULT 0,
            output_tokens BIGINT NOT NULL DEFAULT 0,
            request_count INTEGER NOT NULL DEFAULT 0,
            estimated_cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )


def _get_today_usage() -> tuple[float, int]:
    """Return (estimated_cost_usd, request_count) for today (UTC)."""
    with pool.connection() as conn:
        _ensure_ai_daily_usage_table(conn)
        row = conn.execute(
            "SELECT estimated_cost_usd, request_count FROM ai_daily_usage WHERE usage_date = CURRENT_DATE"
        ).fetchone()
    if not row:
        return 0.0, 0
    return float(row[0] or 0.0), int(row[1] or 0)


def _record_token_usage(model: str, p_tok: int, c_tok: int) -> None:
    cost = _estimate_call_cost_usd(model, p_tok, c_tok)
    with pool.connection() as conn:
        _ensure_ai_daily_usage_table(conn)
        conn.execute(
            "INSERT INTO ai_daily_usage (usage_date, prompt_tokens, output_tokens, request_count, estimated_cost_usd, updated_at) "
            "VALUES (CURRENT_DATE, %s, %s, 1, %s, now()) "
            "ON CONFLICT (usage_date) DO UPDATE SET "
            "prompt_tokens = ai_daily_usage.prompt_tokens + EXCLUDED.prompt_tokens, "
            "output_tokens = ai_daily_usage.output_tokens + EXCLUDED.output_tokens, "
            "request_count = ai_daily_usage.request_count + 1, "
            "estimated_cost_usd = ai_daily_usage.estimated_cost_usd + EXCLUDED.estimated_cost_usd, "
            "updated_at = now()",
            (p_tok, c_tok, cost),
        )


def _record_gemini_usage(model: str, resp: dict) -> None:
    usage = resp.get("usageMetadata") if isinstance(resp, dict) else None
    if not isinstance(usage, dict):
        return
    p_tok = int(usage.get("promptTokenCount") or 0)
    c_tok = int(usage.get("candidatesTokenCount") or 0) + int(usage.get("thoughtsTokenCount") or 0)
    _record_token_usage(model, p_tok, c_tok)


def _enforce_daily_budget() -> None:
    _, _, _, limit = _load_gemini_settings()
    if limit <= 0:
        return
    spent, _ = _get_today_usage()
    if spent >= limit:
        raise HTTPException(
            status_code=429,
            detail=f"Daily AI spend limit (${limit:.2f}/day) reached (today's estimated spend: ${spent:.4f}). An administrator can adjust the limit in Integrations.",
        )


def _lowercase_schema_types(schema: Any) -> Any:
    """Convert Gemini-style uppercase JSON schema types (OBJECT, STRING) to standard lowercase."""
    if isinstance(schema, list):
        return [_lowercase_schema_types(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for k, v in schema.items():
        if k == "type" and isinstance(v, str):
            out[k] = v.lower()
        else:
            out[k] = _lowercase_schema_types(v)
    return out


def _gemini_payload_to_openai(model: str, payload: dict) -> dict:
    messages: list[dict[str, Any]] = []
    sys_parts = ((payload.get("systemInstruction") or {}).get("parts") or [])
    sys_text = "\n".join(str(p.get("text") or "") for p in sys_parts if isinstance(p, dict) and p.get("text")).strip()
    if sys_text:
        messages.append({"role": "system", "content": sys_text})

    for idx_msg, msg in enumerate(payload.get("contents") or []):
        role = msg.get("role")
        parts = msg.get("parts") or []
        if role == "model":
            texts = [str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text") and not p.get("thought")]
            tcs = []
            for idx_fc, p in enumerate(parts):
                if isinstance(p, dict) and "functionCall" in p:
                    fc = p["functionCall"] or {}
                    tcs.append({
                        "id": fc.get("id") or f"call_{idx_msg}_{idx_fc}",
                        "type": "function",
                        "function": {
                            "name": fc.get("name") or "",
                            "arguments": json.dumps(fc.get("args") or {}),
                        },
                    })
            assistant_msg: dict[str, Any] = {"role": "assistant", "content": "\n".join(texts).strip() or None}
            if tcs:
                assistant_msg["tool_calls"] = tcs
            messages.append(assistant_msg)
        else:
            fn_resps = [p["functionResponse"] for p in parts if isinstance(p, dict) and "functionResponse" in p]
            if fn_resps:
                for idx_fr, fr in enumerate(fn_resps):
                    messages.append({
                        "role": "tool",
                        "tool_call_id": fr.get("id") or f"call_{idx_msg - 1}_{idx_fr}",
                        "content": json.dumps(fr.get("response") if fr.get("response") is not None else {}),
                    })
            else:
                texts = [str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text")]
                if texts:
                    messages.append({"role": "user", "content": "\n".join(texts)})

    oa_payload: dict[str, Any] = {"model": model, "messages": messages}
    tool_decls = []
    for t in payload.get("tools") or []:
        for fd in (t.get("functionDeclarations") or []):
            tool_decls.append({
                "type": "function",
                "function": {
                    "name": fd.get("name"),
                    "description": fd.get("description") or "",
                    "parameters": _lowercase_schema_types(fd.get("parameters") or {"type": "object", "properties": {}}),
                },
            })
    if tool_decls:
        oa_payload["tools"] = tool_decls
        fc_mode = ((payload.get("toolConfig") or {}).get("functionCallingConfig") or {}).get("mode")
        if fc_mode == "NONE":
            oa_payload["tool_choice"] = "none"
    return oa_payload


def _openai_response_to_gemini(data: dict) -> dict:
    choices = data.get("choices") or []
    if not choices:
        return {"candidates": []}
    msg = choices[0].get("message") or {}
    parts: list[dict[str, Any]] = []
    if msg.get("content"):
        parts.append({"text": str(msg["content"])})
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        raw_args = fn.get("arguments") or "{}"
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
        except Exception:
            args = {}
        fc: dict[str, Any] = {"name": fn.get("name") or "", "args": args}
        if tc.get("id"):
            fc["id"] = tc["id"]
        parts.append({"functionCall": fc})
    return {"candidates": [{"content": {"parts": parts}}]}


def _call_meta(api_key: str, model: str, payload: dict) -> dict:
    oa_payload = _gemini_payload_to_openai(model, payload)
    req = urllib.request.Request(
        META_AI_API_URL,
        data=json.dumps(oa_payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            usage = data.get("usage") if isinstance(data, dict) else None
            if isinstance(usage, dict):
                _record_token_usage(
                    model,
                    int(usage.get("prompt_tokens") or 0),
                    int(usage.get("completion_tokens") or 0),
                )
            return _openai_response_to_gemini(data)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error", {}).get("message") or raw
        except Exception:
            detail = raw
        raise HTTPException(status_code=502, detail=f"Meta AI API error ({exc.code}): {detail[:240]}")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Meta AI API request failed: {exc}")


def _call_gemini(api_key: str, model: str, payload: dict, *, enforce_budget: bool = True) -> dict:
    if enforce_budget:
        _enforce_daily_budget()
    if _is_muse_model(model):
        pkg = sys.modules.get(__package__)
        call_meta_fn = getattr(pkg, "_call_meta", _call_meta) if pkg else _call_meta
        return call_meta_fn(api_key, model, payload)
    safe_model = urllib.parse.quote(model, safe=".-")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{safe_model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            _record_gemini_usage(model, data)
            return data
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error", {}).get("message") or raw
        except Exception:
            detail = raw
        raise HTTPException(status_code=502, detail=f"Gemini API error ({exc.code}): {detail[:240]}")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini API request failed: {exc}")


_TOOL_DECLARATIONS = [
    {
        "name": "create_agenda",
        "description": "Create a new meeting agenda (draft) in DocketHall.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Agenda title, e.g. 'Special Meeting' or 'Regular City Council Meeting'"},
                "body": {"type": "STRING", "description": "Governing body name, e.g. 'City Council', 'Planning Commission'. Defaults to 'City Council'."},
                "meeting_date": {"type": "STRING", "description": "ISO date YYYY-MM-DD (e.g. '2026-12-01')"},
                "meeting_time": {"type": "STRING", "description": "Time string, e.g. '6:00 PM'"},
            },
            "required": ["title", "meeting_date"],
        },
    },
    {
        "name": "add_agenda_item",
        "description": "Add an agenda item to an existing agenda by agenda_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Numeric ID of the target agenda"},
                "title": {"type": "STRING", "description": "Agenda item title"},
                "section_name": {"type": "STRING", "description": "Agenda section (e.g. 'New Business', 'Consent Agenda', 'Public Hearings')"},
                "description": {"type": "STRING", "description": "Optional summary/notes for the item"},
            },
            "required": ["agenda_id", "title"],
        },
    },
    {
        "name": "create_todo",
        "description": "Create an item in Agenda Todos & Item Backlog for future meetings.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Todo / backlog item title"},
                "due_date": {"type": "STRING", "description": "Optional due date YYYY-MM-DD"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "update_agenda_item",
        "description": "Update an existing item on an in-progress agenda (title, description, section, presenter, recommended_motion, fiscal_impact). Use get_agenda_details first to find item_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "item_id": {"type": "INTEGER", "description": "Existing agenda item ID from get_agenda_details"},
                "title": {"type": "STRING", "description": "Optional updated title"},
                "description": {"type": "STRING", "description": "Optional updated description / background"},
                "section_name": {"type": "STRING", "description": "Optional updated section"},
                "presenter": {"type": "STRING", "description": "Optional presenter"},
                "recommended_motion": {"type": "STRING", "description": "Optional recommended motion"},
                "fiscal_impact": {"type": "STRING", "description": "Optional fiscal impact"},
            },
            "required": ["agenda_id", "item_id"],
        },
    },
    {
        "name": "add_agenda_item_attachment",
        "description": "Attach a text document, memo, or code-research note to an agenda item (creates a downloadable text attachment on the item).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
                "item_id": {"type": "INTEGER", "description": "Optional agenda item ID (defaults to the latest item on the agenda)"},
                "title": {"type": "STRING", "description": "Attachment title (e.g. 'City Code Summary: Llamas')"},
                "content": {"type": "STRING", "description": "Full text content of the attachment"},
            },
            "required": ["agenda_id", "title", "content"],
        },
    },
    {
        "name": "create_notice",
        "description": "Create a NEW public notice, news item, bid, or job posting. Do not use to edit or publish an existing notice; use update_notice instead.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Notice title"},
                "category": {"type": "STRING", "description": "One of: 'Notice', 'News', 'Bid / RFP', 'Job Posting'"},
                "summary": {"type": "STRING", "description": "Short summary"},
                "body": {"type": "STRING", "description": "Full notice text"},
                "is_public": {"type": "BOOLEAN", "description": "Whether to publish immediately (default true)"},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "list_notices",
        "description": "List or search existing City Notices, News, Bids/RFPs, and Job Postings (including drafts).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword/title filter"},
                "status": {"type": "STRING", "description": "Optional filter: 'all', 'draft', or 'published'"},
                "limit": {"type": "INTEGER", "description": "Max notices to return (default 10)"},
            },
        },
    },
    {
        "name": "update_notice",
        "description": "Update, publish, or unpublish an existing City Notice by notice_id or title_match.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "notice_id": {"type": "INTEGER", "description": "Numeric ID of the notice"},
                "title_match": {"type": "STRING", "description": "Existing notice title to match if notice_id is unknown"},
                "title": {"type": "STRING", "description": "Updated title"},
                "category": {"type": "STRING", "description": "Updated category: 'Notice', 'News', 'Bid / RFP', or 'Job Posting'"},
                "summary": {"type": "STRING", "description": "Updated summary"},
                "body": {"type": "STRING", "description": "Updated body text"},
                "is_public": {"type": "BOOLEAN", "description": "Set true to publish or false to unpublish to draft"},
            },
        },
    },
    {
        "name": "create_blog_post",
        "description": "Create a NEW City Blog article (draft or published). Do not use to publish or edit an existing post; use list_blog_posts and update_blog_post instead.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Blog post title"},
                "summary": {"type": "STRING", "description": "Short excerpt"},
                "body": {"type": "STRING", "description": "Article body text"},
                "is_published": {"type": "BOOLEAN", "description": "Publish immediately (default false = draft)"},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "list_blog_posts",
        "description": "List or search existing City Blog posts (including drafts and published articles).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword/title filter"},
                "status": {"type": "STRING", "description": "Optional filter: 'all', 'draft', or 'published'"},
                "limit": {"type": "INTEGER", "description": "Max posts to return (default 10)"},
            },
        },
    },
    {
        "name": "update_blog_post",
        "description": "Update, publish, or unpublish an existing City Blog post by post_id or title_match.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "post_id": {"type": "INTEGER", "description": "Numeric ID of the blog post"},
                "title_match": {"type": "STRING", "description": "Existing blog post title or slug to match if post_id is unknown"},
                "title": {"type": "STRING", "description": "Updated post title"},
                "summary": {"type": "STRING", "description": "Updated excerpt / lead-in"},
                "body": {"type": "STRING", "description": "Updated article body"},
                "is_published": {"type": "BOOLEAN", "description": "Set true to publish or false to revert to draft"},
            },
        },
    },
    {
        "name": "create_calendar_event",
        "description": "Add an event or meeting to the municipal calendar.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Event title"},
                "event_date": {"type": "STRING", "description": "Date YYYY-MM-DD"},
                "start_time": {"type": "STRING", "description": "Start time, e.g. '6:00 PM'"},
                "location": {"type": "STRING", "description": "Event location"},
                "description": {"type": "STRING", "description": "Event details"},
            },
            "required": ["title", "event_date"],
        },
    },
    {
        "name": "update_urgent_alert",
        "description": "Enable, update, or clear the site-wide urgent alert banner on the public portal.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "enabled": {"type": "BOOLEAN", "description": "True to show the banner, False to hide it"},
                "message": {"type": "STRING", "description": "Banner message text"},
            },
            "required": ["enabled"],
        },
    },
    {
        "name": "list_agendas",
        "description": "List recent or upcoming agendas in DocketHall.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Max agendas to return (default 8)"},
            },
        },
    },
    {
        "name": "search_agendas",
        "description": (
            "Search municipal meeting agendas, agenda items, uploaded PDF agenda packets, and uploaded PDF minutes "
            "by keyword or phrase. Returns matching agendas with text excerpts."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Keywords or phrase to search for in agendas, packets, or minutes"},
                "limit": {"type": "INTEGER", "description": "Max matching agendas to return (default 6, max 15)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "finalize_agenda",
        "description": "Finalize and publish an agenda by agenda_id so it appears on the public portal.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Numeric ID of the agenda to finalize"},
            },
            "required": ["agenda_id"],
        },
    },
    {
        "name": "create_permit",
        "description": "Create a permit or land-use application (e.g., Variance Application, Building Permit, Zoning Permit, Conditional Use Permit, Mechanical/Plumbing Permit, Small Craft Permit).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_type_name": {"type": "STRING", "description": "Permit type (e.g. 'Variance Application', 'Building Permit', 'Zoning Permit', 'Conditional Use Permit')"},
                "permit_use_name": {"type": "STRING", "description": "Optional specific use (e.g. 'New Home', 'Reroof', 'Fence (over 7 feet)')"},
                "property_address": {"type": "STRING", "description": "Street address for the permit/variance"},
                "applicant_name": {"type": "STRING", "description": "Applicant name (defaults to 'Admin Intake' if not specified)"},
                "applicant_email": {"type": "STRING", "description": "Optional applicant email"},
                "applicant_phone": {"type": "STRING", "description": "Optional applicant phone"},
                "description": {"type": "STRING", "description": "Project or variance description"},
            },
            "required": ["permit_type_name", "property_address"],
        },
    },
    {
        "name": "update_permit_status",
        "description": "Update the status of an existing permit by permit_number (e.g. PRM-2026-0001).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number"},
                "status": {"type": "STRING", "description": "New status: submitted, in_review, approved, issued, denied, closed"},
                "notes": {"type": "STRING", "description": "Optional review notes"},
            },
            "required": ["permit_number", "status"],
        },
    },
    {
        "name": "schedule_inspection",
        "description": "Schedule an inspection for an existing permit by permit_number.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number"},
                "inspection_type": {"type": "STRING", "description": "Inspection type (e.g. 'Framing', 'Final', 'Footing', 'Plumbing', 'Site')"},
                "scheduled_date": {"type": "STRING", "description": "Date YYYY-MM-DD"},
                "inspector": {"type": "STRING", "description": "Optional inspector name"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["permit_number", "inspection_type", "scheduled_date"],
        },
    },
    {
        "name": "list_permits",
        "description": "List or search existing permits and variance applications.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by address, permit number, or type"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
    },
    {
        "name": "get_permit_details",
        "description": "Fetch full details, custom/planning fields, fee payment status, and attached documents for a specific permit or variance application.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Permit number (e.g. 'PRM-2026-0001')"},
            },
            "required": ["permit_number"],
        },
    },
    {
        "name": "list_complaints",
        "description": "List or search code-enforcement complaints by complaint number, property address, ordinance section, or description.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by complaint number, address, or keyword"},
                "status": {"type": "STRING", "description": "Optional status filter (e.g. 'submitted', 'investigating', 'resolved')"},
            },
        },
    },
    {
        "name": "get_complaint_details",
        "description": "Fetch full details, alleged conduct, ordinance section, investigation report, and non-confidential documents for a specific complaint (e.g. 'CMP-2026-0002').",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "complaint_number": {"type": "STRING", "description": "Complaint number (e.g. 'CMP-2026-0002')"},
            },
            "required": ["complaint_number"],
        },
    },
    {
        "name": "create_complaint",
        "description": "Log a code-enforcement or administrative complaint.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "property_address": {"type": "STRING", "description": "Subject property address"},
                "description": {"type": "STRING", "description": "Complaint / conduct description"},
                "ordinance_section": {"type": "STRING", "description": "Optional city code section (e.g. '605.020')"},
                "complainant_name": {"type": "STRING", "description": "Optional complainant name"},
                "is_anonymous": {"type": "BOOLEAN", "description": "True if anonymous"},
            },
            "required": ["description"],
        },
    },
    {
        "name": "create_work_order",
        "description": "Create a 311 / Public Works work order (e.g. pothole, streetlight, snowplow, tree, water leak).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "category": {"type": "STRING", "description": "Category (e.g. 'Pothole / Street', 'Snow / Ice', 'Tree / Parks', 'Water / Sewer', 'Streetlight')"},
                "location": {"type": "STRING", "description": "Street address or intersection"},
                "description": {"type": "STRING", "description": "Work order description"},
                "priority": {"type": "STRING", "description": "low, normal, high, or urgent"},
            },
            "required": ["location", "description"],
        },
    },
    {
        "name": "create_public_record",
        "description": "Add a document to the Public Records repository (Policy, Contract, Resolution, Ordinance, Agreement, Guide).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Document title"},
                "category": {"type": "STRING", "description": "Policy, Contract, Resolution, Ordinance, Agreement, or Guide"},
                "counterparty": {"type": "STRING", "description": "Optional counterparty or department"},
                "notes": {"type": "STRING", "description": "Optional summary/notes"},
                "is_public": {"type": "BOOLEAN", "description": "Publish publicly (default true)"},
            },
            "required": ["title", "category"],
        },
    },
    {
        "name": "search_records",
        "description": "Search Public Records / City Documents (policies, guides, ordinances, forms) by keyword and list their attached files.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keyword(s)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_record_file",
        "description": "Extract and read the text content of an attached file (PDF, DOCX, TXT, etc.) from Public Records using its file_id from search_records.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "file_id": {"type": "INTEGER", "description": "File ID returned by search_records"},
            },
            "required": ["file_id"],
        },
    },
    {
        "name": "search_city_code",
        "description": "Search the Municipal City Code by keyword(s) or section number. Returns matching sections with their chapter, parent topic, and text. Always check the chapter/parent to ensure a section applies (e.g. don't cite Floodplain § 405 for general zoning unless floodplain is relevant), and cite the exact section_number returned.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Keyword(s) or section number (e.g. '605.020', 'dogs', 'fence')"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_city_code_section",
        "description": "Fetch the full text of a specific Municipal City Code section by section_number.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "section_number": {"type": "STRING", "description": "Exact section number (e.g. '605.020')"},
            },
            "required": ["section_number"],
        },
    },
    {
        "name": "search_portal_info",
        "description": "Search City Info Pages, FAQs, Public Notices, Blog Posts, and Forms for answers to resident or admin questions.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keyword(s)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "create_directory_entry",
        "description": "Add a staff member, department, or elected official to the City Directory.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING", "description": "Full name or office name"},
                "title_role": {"type": "STRING", "description": "Title or role (e.g. 'City Clerk', 'Councilmember')"},
                "department": {"type": "STRING", "description": "Department"},
                "email": {"type": "STRING", "description": "Email address"},
                "phone": {"type": "STRING", "description": "Phone number"},
                "is_elected": {"type": "BOOLEAN", "description": "True for elected officials"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "create_faq",
        "description": "Add a Frequently Asked Question to the City Directory / FAQ section.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "question": {"type": "STRING", "description": "FAQ question"},
                "answer": {"type": "STRING", "description": "FAQ answer"},
                "category": {"type": "STRING", "description": "Category (e.g. 'General', 'Permits', 'Utilities')"},
            },
            "required": ["question", "answer"],
        },
    },
    {
        "name": "create_page",
        "description": "Create a NEW custom City Information Page. Do not use to publish or edit an existing page; use list_pages and update_page instead.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Page title"},
                "summary": {"type": "STRING", "description": "Short summary"},
                "body": {"type": "STRING", "description": "Page content"},
                "is_public": {"type": "BOOLEAN", "description": "Publish publicly (default true)"},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "list_pages",
        "description": "List or search existing City Information Pages (including unpublished drafts).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "search": {"type": "STRING", "description": "Optional keyword/title filter"},
                "limit": {"type": "INTEGER", "description": "Max pages to return (default 10)"},
            },
        },
    },
    {
        "name": "update_page",
        "description": "Update, publish, or unpublish an existing City Information Page by page_id or title_match.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "page_id": {"type": "INTEGER", "description": "Numeric ID of the page"},
                "title_match": {"type": "STRING", "description": "Existing page title or slug to match if page_id is unknown"},
                "title": {"type": "STRING", "description": "Updated page title"},
                "summary": {"type": "STRING", "description": "Updated summary"},
                "body": {"type": "STRING", "description": "Updated page content"},
                "is_public": {"type": "BOOLEAN", "description": "Set true to publish or false to unpublish"},
            },
        },
    },
    {
        "name": "add_contractor_license",
        "description": "Add a contractor license record.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "business_name": {"type": "STRING", "description": "Contractor business name"},
                "license_number": {"type": "STRING", "description": "License number"},
                "license_type": {"type": "STRING", "description": "e.g. 'General Contractor', 'Plumbing', 'Mechanical', 'Electrical'"},
                "email": {"type": "STRING", "description": "Contact email"},
                "phone": {"type": "STRING", "description": "Contact phone"},
            },
            "required": ["business_name", "license_number"],
        },
    },
    {
        "name": "create_utility_bill",
        "description": "Create a municipal utility bill (water/sewer/trash).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "account_number": {"type": "STRING", "description": "Utility account number"},
                "payer_name": {"type": "STRING", "description": "Resident / customer name"},
                "service_address": {"type": "STRING", "description": "Service address"},
                "amount_due": {"type": "STRING", "description": "Amount due (e.g. '85.50')"},
                "due_date": {"type": "STRING", "description": "Due date YYYY-MM-DD"},
                "description": {"type": "STRING", "description": "Optional billing period description"},
            },
            "required": ["payer_name", "service_address", "amount_due"],
        },
    },
    {
        "name": "create_citation",
        "description": "Create a municipal code or parking citation.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "payer_name": {"type": "STRING", "description": "Respondent name"},
                "service_address": {"type": "STRING", "description": "Property or location"},
                "description": {"type": "STRING", "description": "Violation description"},
                "amount_due": {"type": "STRING", "description": "Fine amount (e.g. '100.00')"},
                "due_date": {"type": "STRING", "description": "Due date YYYY-MM-DD"},
            },
            "required": ["payer_name", "description", "amount_due"],
        },
    },
    {
        "name": "toggle_module",
        "description": "Enable or disable a DocketHall module (agendas, permits, codification, records, complaints, calendar, communications, licensing, citations, utilities).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "module_id": {"type": "STRING", "description": "Module ID"},
                "enabled": {"type": "BOOLEAN", "description": "True to enable, False to disable"},
            },
            "required": ["module_id", "enabled"],
        },
    },
    {
        "name": "update_branding",
        "description": "Update general city preferences (city title, default meeting time, meeting location, footer text).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "city_title": {"type": "STRING", "description": "City title"},
                "meeting_time": {"type": "STRING", "description": "Default meeting time"},
                "meeting_location": {"type": "STRING", "description": "Default meeting location"},
                "footer_text": {"type": "STRING", "description": "Footer contact/hours text"},
            },
        },
    },
    {
        "name": "get_agenda_details",
        "description": "Fetch full details and agenda items for a specific meeting agenda by agenda_id.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "agenda_id": {"type": "INTEGER", "description": "Agenda ID"},
            },
            "required": ["agenda_id"],
        },
    },
    {
        "name": "list_backlog_todos",
        "description": "List or search agenda backlog / todo items.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search keyword"},
                "status": {"type": "STRING", "description": "Optional status ('open' or 'done')"},
            },
        },
    },
    {
        "name": "list_inspections",
        "description": "List or search permit inspections by permit number or result.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "permit_number": {"type": "STRING", "description": "Optional permit number filter"},
                "result": {"type": "STRING", "description": "Optional result filter ('scheduled', 'passed', 'failed')"},
            },
        },
    },
    {
        "name": "list_work_orders",
        "description": "List or search 311 / Public Works work orders.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by work order number, location, or description"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
    },
    {
        "name": "list_foia_requests",
        "description": "List or search Public Records / FOIA requests.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search by request number, subject, or requester"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
    },
    {
        "name": "list_calendar_events",
        "description": "List or search upcoming municipal calendar events.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional keyword"},
                "from_date": {"type": "STRING", "description": "Optional start date YYYY-MM-DD"},
            },
        },
    },
    {
        "name": "search_directory",
        "description": "Search City Directory contacts (staff, departments, elected officials).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional name, role, or department"},
            },
        },
    },
    {
        "name": "list_forms",
        "description": "List or search published City Forms and Polls.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional keyword"},
            },
        },
    },
    {
        "name": "list_contractor_licenses",
        "description": "List or search licensed contractors.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional business name or license number"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
    },
    {
        "name": "list_utility_bills",
        "description": "List or search municipal utility billing statements.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional reference, account number, payer name, or address"},
                "payment_status": {"type": "STRING", "description": "Optional status ('unpaid', 'paid')"},
            },
        },
    },
    {
        "name": "list_citations",
        "description": "List or search municipal citations.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional reference number, payer name, or address"},
                "payment_status": {"type": "STRING", "description": "Optional status ('unpaid', 'paid')"},
            },
        },
    },
    {
        "name": "list_compliance_programs",
        "description": "List or search Rental & Fire Recurring Compliance Programs by property address, owner, parcel ID, certificate number, or program type.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional property address, owner name, parcel ID, or certificate number"},
                "program_type": {"type": "STRING", "description": "Optional program type (e.g. 'Rental Housing', 'Fire Inspection')"},
                "status": {"type": "STRING", "description": "Optional status ('active', 'inactive', 'suspended')"},
            },
        },
    },
    {
        "name": "list_facility_reservations",
        "description": "List or search municipal facility reservations by reservation number, facility name, event title, or requester.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search keyword"},
                "status": {"type": "STRING", "description": "Optional status ('pending', 'approved', 'denied', 'cancelled')"},
            },
        },
    },
    {
        "name": "list_facilities",
        "description": "List available reservable municipal facilities (parks, pavilions, halls) and their fees.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "create_facility",
        "description": "Add a new reservable municipal facility (only after the user confirms they want to create it).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING", "description": "Facility name (e.g. 'Tighe-Schmitz Park Pavilion')"},
                "description": {"type": "STRING", "description": "Optional description"},
                "daily_fee": {"type": "STRING", "description": "Optional daily fee (e.g. '$50.00')"},
                "hourly_fee": {"type": "STRING", "description": "Optional hourly fee"},
                "capacity": {"type": "STRING", "description": "Optional capacity"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "create_facility_reservation",
        "description": "Create a municipal facility reservation request (e.g. park pavilion or hall booking).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "facility_name": {"type": "STRING", "description": "Facility name (e.g. 'Tighe-Schmitz Park Pavilion')"},
                "event_date": {"type": "STRING", "description": "Event date YYYY-MM-DD"},
                "event_title": {"type": "STRING", "description": "Event title or purpose (default 'Park Pavilion Reservation')"},
                "requester_name": {"type": "STRING", "description": "Requester name (defaults to current user)"},
                "start_time": {"type": "STRING", "description": "Optional start time (e.g. '3:00 PM')"},
                "end_time": {"type": "STRING", "description": "Optional end time (e.g. '5:00 PM')"},
                "requester_email": {"type": "STRING", "description": "Optional email"},
                "requester_phone": {"type": "STRING", "description": "Optional phone"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["facility_name", "event_date"],
        },
    },
    {
        "name": "search_external_website",
        "description": (
            "Search the configured external municipal website(s) for information not found in DocketHall "
            "(such as services, forms, contacts, or notices hosted on the city's main website)."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keywords or topic"},
                "site_url": {"type": "STRING", "description": "Optional specific configured website URL to search"},
            },
            "required": ["query"],
        },
    },
] + EXT_TOOL_DECLARATIONS


_TOOL_ACCESS: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "create_agenda": ("agendas", ("agendas.manage",)),
    "add_agenda_item": ("agendas", ("agendas.manage",)),
    "update_agenda_item": ("agendas", ("agendas.manage",)),
    "add_agenda_item_attachment": ("agendas", ("agendas.manage",)),
    "create_todo": ("agendas", ("agendas.manage",)),
    "list_agendas": ("agendas", ("agendas.manage", "agendas.submit")),
    "finalize_agenda": ("agendas", ("agendas.manage",)),
    "create_notice": ("communications", ("notices.manage",)),
    "list_notices": ("communications", ("notices.manage",)),
    "update_notice": ("communications", ("notices.manage",)),
    "create_blog_post": ("communications", ("blog.manage",)),
    "list_blog_posts": ("communications", ("blog.manage",)),
    "update_blog_post": ("communications", ("blog.manage",)),
    "update_urgent_alert": ("communications", ("notices.manage", "pages.manage")),
    "create_directory_entry": ("communications", ("directory.manage",)),
    "create_faq": ("communications", ("directory.manage",)),
    "create_page": ("communications", ("pages.manage",)),
    "list_pages": ("communications", ("pages.manage",)),
    "update_page": ("communications", ("pages.manage",)),
    "search_portal_info": ("communications", ()),
    "create_calendar_event": ("calendar", ("calendar.manage",)),
    "create_permit": ("permits", ("permits.manage", "permits.submit")),
    "update_permit_status": ("permits", ("permits.manage",)),
    "schedule_inspection": ("permits", ("permits.manage",)),
    "list_permits": ("permits", ("permits.manage",)),
    "get_permit_details": ("permits", ("permits.manage",)),
    "create_complaint": ("complaints", ("complaints.manage", "complaints.submit")),
    "list_complaints": ("complaints", ("complaints.manage", "complaints.log")),
    "get_complaint_details": ("complaints", ("complaints.manage", "complaints.log")),
    "create_work_order": ("complaints", ("complaints.manage",)),
    "create_public_record": ("records", ("records.manage",)),
    "search_records": ("records", ("records.manage", "records.view")),
    "read_record_file": ("records", ("records.manage", "records.view")),
    "search_agendas": ("agendas", ()),
    "search_city_code": ("codification", ()),
    "get_city_code_section": ("codification", ()),
    "add_contractor_license": ("licensing", ("licensing.manage",)),
    "create_utility_bill": ("utilities", ("utilities.manage",)),
    "create_citation": ("citations", ("citations.manage",)),
    "toggle_module": (None, ("__admin__",)),
    "update_branding": (None, ("__admin__",)),
    "get_agenda_details": ("agendas", ("agendas.manage", "agendas.submit")),
    "list_backlog_todos": ("agendas", ("agendas.manage",)),
    "list_inspections": ("permits", ("permits.manage",)),
    "list_work_orders": ("complaints", ("complaints.manage",)),
    "list_foia_requests": ("records", ("records.manage", "records.view")),
    "list_calendar_events": ("calendar", ()),
    "search_directory": ("communications", ()),
    "list_forms": ("communications", ()),
    "list_contractor_licenses": ("licensing", ("licensing.manage",)),
    "list_utility_bills": ("utilities", ("utilities.manage",)),
    "list_citations": ("citations", ("citations.manage",)),
    "list_compliance_programs": ("licensing", ("licensing.manage",)),
    "list_facility_reservations": ("calendar", ("calendar.manage",)),
    "list_facilities": ("calendar", ()),
    "create_facility": ("calendar", ("calendar.manage",)),
    "create_facility_reservation": ("calendar", ("calendar.manage",)),
    "search_external_website": ("ai_assistant", ()),
    **EXT_TOOL_ACCESS,
}


_PUBLIC_USER: dict = {"id": 0, "username": "public", "role": "public", "permissions": []}

_PUBLIC_TOOL_NAMES: frozenset[str] = frozenset({
    "search_city_code",
    "get_city_code_section",
    "search_portal_info",
    "search_directory",
    "list_faqs",
    "list_calendar_events",
    "list_facilities",
    "list_forms",
    "list_agendas",
    "search_agendas",
    "get_agenda_details",
    "list_notices",
    "list_blog_posts",
    "list_pages",
    "search_records",
    "search_external_website",
})

_PUBLIC_RATE_LOCK = threading.Lock()
_PUBLIC_RATE_HITS: dict[str, list[float]] = {}


def _check_public_ai_rate_limit(request: Request, limit: int = 20, window_sec: int = 300) -> None:
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (request.client.host if request.client else "unknown")
    now = time.monotonic()
    with _PUBLIC_RATE_LOCK:
        hits = [t for t in _PUBLIC_RATE_HITS.get(ip, []) if now - t < window_sec]
        if len(hits) >= limit:
            raise HTTPException(status_code=429, detail="Too many requests. Please wait a few minutes and try again.")
        hits.append(now)
        _PUBLIC_RATE_HITS[ip] = hits


def _check_tool_access(name: str, user: dict) -> str | None:
    """Return None if user may run tool `name`, otherwise a human-readable denial reason."""
    policy = _TOOL_ACCESS.get(name)
    if policy is None:
        return f"Unknown or unauthorized tool: {name}"
    mod_id, perms = policy
    if mod_id and not is_module_enabled(mod_id):
        return f"The '{mod_id}' module is currently disabled."
    if user.get("role") == "public":
        if name not in _PUBLIC_TOOL_NAMES:
            return "This tool is not available on the public portal."
        return None
    if "__admin__" in perms:
        if user.get("role") != "admin":
            return "Administrator access is required for this action."
        return None
    if perms and not any(has_permission(user, p) for p in perms):
        return f"Insufficient permissions for '{name}' (requires one of: {', '.join(perms)})."
    return None


def _allowed_tools_for_user(user: dict) -> list[dict]:
    has_ext = (not is_demo_mode()) and bool(_load_external_search_urls())
    return [
        decl for decl in _TOOL_DECLARATIONS
        if _check_tool_access(decl["name"], user) is None
        and (decl["name"] != "search_external_website" or has_ext)
    ]


def _find_active_facility(conn, fname_req: str):
    """Look up an active reservable facility by exact name or search terms."""
    fac = conn.execute(
        "SELECT id, name, daily_fee, hourly_fee FROM reservable_facilities WHERE is_active = TRUE AND LOWER(name) = LOWER(%s)",
        (fname_req,),
    ).fetchone()
    if not fac:
        terms = _extract_search_terms(fname_req)
        if terms:
            conds = " AND ".join("name ILIKE %s" for _ in terms)
            fac = conn.execute(
                f"SELECT id, name, daily_fee, hourly_fee FROM reservable_facilities WHERE is_active = TRUE AND ({conds}) ORDER BY id ASC LIMIT 1",
                tuple(f"%{t}%" for t in terms),
            ).fetchone()
    return fac


def _find_cms_record(conn, table: str, rec_id, title_match: str, *, has_slug: bool = True):
    """Find a CMS row (blog_posts, city_notices, city_pages) by ID, exact slug/title, or fuzzy title."""
    if rec_id is not None:
        try:
            rid = int(rec_id)
            row = conn.execute(f"SELECT id, title FROM {table} WHERE id = %s", (rid,)).fetchone()
            if row:
                return row
        except (TypeError, ValueError):
            pass
    match = (title_match or "").strip()
    if not match:
        return None
    if has_slug:
        slug_guess = _slugify(match, "")
        if slug_guess:
            row = conn.execute(
                f"SELECT id, title FROM {table} WHERE slug = %s ORDER BY id DESC LIMIT 1",
                (slug_guess,),
            ).fetchone()
            if row:
                return row
    row = conn.execute(
        f"SELECT id, title FROM {table} WHERE LOWER(trim(title)) = LOWER(%s) ORDER BY id DESC LIMIT 1",
        (match,),
    ).fetchone()
    if row:
        return row
    return conn.execute(
        f"SELECT id, title FROM {table} WHERE title ILIKE %s ORDER BY id DESC LIMIT 1",
        (f"%{match}%",),
    ).fetchone()


def _format_blog_body(body_txt: str) -> str:
    txt = body_txt.strip()
    if not txt:
        return ""
    return txt if txt.lstrip().startswith("<") else f"<p>{txt}</p>"


_SEARCH_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "city", "do", "does",
    "for", "from", "have", "how", "i", "in", "is", "it", "many", "much", "my",
    "of", "on", "or", "the", "this", "to", "what", "when", "where", "which",
    "who", "with", "you", "your",
}


def _extract_search_terms(query: str) -> list[str]:
    words = [w.strip(".,?!;:\"'()[]{}") for w in (query or "").lower().split()]
    terms = [w for w in words if len(w) >= 2 and w not in _SEARCH_STOPWORDS]
    if not terms and (query or "").strip():
        terms = [(query or "").strip()]
    return terms[:6]


def _extract_document_text(filename: str, content_type: str, data: bytes, max_chars: int = 12000) -> tuple[str, bool]:
    lower = (filename or "").lower()
    ctype = (content_type or "").lower()
    text = ""
    if lower.endswith(".pdf") or "pdf" in ctype:
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            chunks = []
            total = 0
            for page in doc:
                t = page.get_text("text") or ""
                chunks.append(t)
                total += len(t)
                if total >= max_chars:
                    break
            text = "\n".join(chunks)
        finally:
            doc.close()
    elif lower.endswith(".docx") or "wordprocessingml" in ctype:
        import io
        import xml.etree.ElementTree as ET
        import zipfile
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        text = " ".join(t.strip() for t in root.itertext() if t and t.strip())
    elif lower.endswith((".txt", ".md", ".csv", ".json", ".html", ".xml")) or ctype.startswith("text/"):
        text = data.decode("utf-8", errors="replace")
    else:
        return (f"[Binary file {filename} ({ctype or 'unknown'}, {len(data)} bytes) cannot be extracted as plain text.]", False)
    text = text.strip()
    return (text[:max_chars], len(text) > max_chars)


__all__ = [
    "DEFAULT_DAILY_SPEND_LIMIT_USD",
    "DEFAULT_GEMINI_MODEL",
    "DEMO_DAILY_SPEND_LIMIT_USD",
    "DEMO_GEMINI_MODEL",
    "EXT_READ_ONLY_TOOLS",
    "EXT_TOOL_ACCESS",
    "EXT_TOOL_DECLARATIONS",
    "META_AI_API_URL",
    "_ALLOWED_MODELS",
    "_MODEL_RATES_PER_M",
    "_PUBLIC_RATE_HITS",
    "_PUBLIC_RATE_LOCK",
    "_PUBLIC_TOOL_NAMES",
    "_PUBLIC_USER",
    "_SEARCH_STOPWORDS",
    "_SLUG_RE",
    "_TOOL_ACCESS",
    "_TOOL_DECLARATIONS",
    "_allowed_tools_for_user",
    "_call_gemini",
    "_call_meta",
    "_check_public_ai_rate_limit",
    "_check_tool_access",
    "_default_daily_limit_usd",
    "_enforce_daily_budget",
    "_ensure_ai_daily_usage_table",
    "_estimate_call_cost_usd",
    "_extract_document_text",
    "_extract_search_terms",
    "_find_active_facility",
    "_find_cms_record",
    "_format_blog_body",
    "_gemini_payload_to_openai",
    "_get_today_usage",
    "_is_muse_model",
    "_load_external_search_urls",
    "_load_gemini_config",
    "_load_gemini_settings",
    "_load_provider_keys",
    "_lowercase_schema_types",
    "_openai_response_to_gemini",
    "_parse_daily_limit",
    "_record_gemini_usage",
    "_record_token_usage",
    "_slugify",
]


