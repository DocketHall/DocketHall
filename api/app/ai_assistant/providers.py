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

from contextlib import contextmanager
import json
import logging
import os
import re
import sys
import threading
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from fastapi import HTTPException

from ..auth import is_demo_mode
from ..db import pool

logger = logging.getLogger(__name__)

_MAX_UPSTREAM_JSON_BYTES = 4 * 1024 * 1024
_MAX_UPSTREAM_ERR_BYTES = 65536
_MAX_SSE_LINE_BYTES = 256 * 1024
_MAX_SSE_TOTAL_BYTES = 8 * 1024 * 1024

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_MUSE_MODEL = "muse-ember-1.1"
DEMO_GEMINI_MODEL = "gemini-3.5-flash-lite"
META_AI_API_URL = os.environ.get("META_AI_API_URL") or "https://api.meta.ai/v1/chat/completions"
DEFAULT_DAILY_SPEND_LIMIT_USD = 1.00
DEMO_DAILY_SPEND_LIMIT_USD = 1.00
_ALLOWED_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.8-pro",
    "muse-ember-1.1",
)
# Conservative USD per 1M tokens: (input, output)
_MODEL_RATES_PER_M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite": (0.10, 0.40),
    "gemini-3.8-flash": (0.30, 2.50),
    "gemini-3.8-pro": (1.25, 10.00),
    "muse-ember-1.1": (0.10, 0.20),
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

    from ..crypto import decrypt_secret
    from ..auth import _read_env_or_file

    env_gemini_key = _read_env_or_file("GEMINI_API_KEY")
    if g_row and g_row[1] and (g_row[2] or "").strip():
        gemini_key, gemini_source = decrypt_secret(g_row[2].strip()), "integrations"
    elif env_gemini_key:
        gemini_key, gemini_source = env_gemini_key, "env"
    else:
        gemini_key, gemini_source = "", "none"

    env_meta_key = _read_env_or_file("META_API_KEY") or _read_env_or_file("META_AI_API_KEY")
    if m_row and m_row[1] and (m_row[2] or "").strip():
        meta_key, meta_source = decrypt_secret(m_row[2].strip()), "integrations"
    elif env_meta_key:
        meta_key, meta_source = env_meta_key, "env"
    else:
        meta_key, meta_source = "", "none"

    if demo:
        model = DEMO_GEMINI_MODEL
        limit = DEMO_DAILY_SPEND_LIMIT_USD
    else:
        raw_model = (cfg.get("model") or os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
        if raw_model in _ALLOWED_MODELS:
            model = raw_model
        elif _is_muse_model(raw_model):
            model = DEFAULT_MUSE_MODEL
        else:
            model = DEFAULT_GEMINI_MODEL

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


def _record_token_usage(model: str, p_tok: int, c_tok: int, min_cost_usd: float = 0.0) -> None:
    cost = max(min_cost_usd, _estimate_call_cost_usd(model, p_tok, c_tok))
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


class _UsageMeter:
    """What one provider call has reported so far. `_metered_call` records it once, when the call ends."""

    def __init__(self) -> None:
        self.tokens: tuple[int, int] | None = None
        self.finished = False
        self.refused = False

    def note_gemini(self, chunk: Any) -> None:
        usage = chunk.get("usageMetadata") if isinstance(chunk, dict) else None
        if isinstance(usage, dict) and usage:
            self.tokens = (
                int(usage.get("promptTokenCount") or 0),
                int(usage.get("candidatesTokenCount") or 0) + int(usage.get("thoughtsTokenCount") or 0),
            )

    def note_openai(self, chunk: Any) -> None:
        usage = chunk.get("usage") if isinstance(chunk, dict) else None
        if isinstance(usage, dict) and usage:
            self.tokens = (int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0))


def _record_gemini_usage(model: str, resp: dict) -> None:
    meter = _UsageMeter()
    meter.note_gemini(resp)
    if meter.tokens is not None:
        _record_token_usage(model, *meter.tokens)


@contextmanager
def _metered_call(model: str):
    """Count one provider call against the daily limit exactly once, however it ends.

    A call that ends early (error, timeout, reader gone) or reports no usage may still be billed,
    so it is charged at least the estimate that was reserved for it. Only a request the provider
    turned away (HTTP 4xx) costs nothing.
    """
    meter = _UsageMeter()
    try:
        yield meter
    finally:
        if not meter.refused:
            p_tok, c_tok = meter.tokens or (0, 0)
            complete = meter.finished and meter.tokens is not None
            _record_token_usage(model, p_tok, c_tok, 0.0 if complete else _estimate_reserve_usd(model))


_BUDGET_LOCK = threading.Lock()
_INFLIGHT_RESERVED_USD: dict[str, float] = {}
_RESERVE_ESTIMATE_USD = 0.01


def _estimate_reserve_usd(model: str) -> float:
    in_rate, out_rate = _MODEL_RATES_PER_M.get(model, (0.30, 2.50))
    est = (in_rate * 8000.0 + out_rate * 2000.0) / 1_000_000.0
    return max(_RESERVE_ESTIMATE_USD, round(est, 4))


def _inflight_tenant_key() -> str:
    from ..tenancy import get_current_tenant_slug

    return (get_current_tenant_slug() or "default").strip().lower() or "default"


def _enforce_daily_budget() -> None:
    _, _, _, limit = _load_gemini_settings()
    if limit <= 0:
        return
    spent, _ = _get_today_usage()
    tkey = _inflight_tenant_key()
    with _BUDGET_LOCK:
        effective = spent + _INFLIGHT_RESERVED_USD.get(tkey, 0.0)
    if effective >= limit:
        raise HTTPException(
            status_code=429,
            detail=f"Daily AI spend limit (${limit:.2f}/day) reached (today's estimated spend: ${spent:.4f}). An administrator can adjust the limit in Integrations.",
        )


@contextmanager
def _reserve_daily_budget(enforce: bool):
    if not enforce:
        yield
        return
    _, model, _, limit = _load_gemini_settings()
    if limit <= 0:
        yield
        return
    spent, _ = _get_today_usage()
    tkey = _inflight_tenant_key()
    reserved = 0.0
    reserve_amt = _estimate_reserve_usd(model)
    with _BUDGET_LOCK:
        cur_inflight = _INFLIGHT_RESERVED_USD.get(tkey, 0.0)
        if spent + cur_inflight >= limit:
            raise HTTPException(
                status_code=429,
                detail=f"Daily AI spend limit (${limit:.2f}/day) reached (today's estimated spend: ${spent:.4f}). An administrator can adjust the limit in Integrations.",
            )
        reserved = reserve_amt
        _INFLIGHT_RESERVED_USD[tkey] = cur_inflight + reserved
    try:
        yield
    finally:
        if reserved:
            with _BUDGET_LOCK:
                rem = max(0.0, _INFLIGHT_RESERVED_USD.get(tkey, 0.0) - reserved)
                if rem <= 0.0:
                    _INFLIGHT_RESERVED_USD.pop(tkey, None)
                else:
                    _INFLIGHT_RESERVED_USD[tkey] = rem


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
    fc_mode = ((payload.get("toolConfig") or {}).get("functionCallingConfig") or {}).get("mode")
    if tool_decls and fc_mode != "NONE":
        oa_payload["tools"] = tool_decls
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


def _open_provider(req: urllib.request.Request, meter: _UsageMeter):
    try:
        return urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as exc:
        meter.refused = 400 <= exc.code < 500
        raise


def _call_meta(api_key: str, model: str, payload: dict) -> dict:
    oa_payload = _gemini_payload_to_openai(model, payload)
    req = urllib.request.Request(
        META_AI_API_URL,
        data=json.dumps(oa_payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with _metered_call(model) as meter, _open_provider(req, meter) as resp:
            body_bytes = resp.read(_MAX_UPSTREAM_JSON_BYTES + 1)
            if len(body_bytes) > _MAX_UPSTREAM_JSON_BYTES:
                raise ValueError("AI provider response exceeded size limit")
            data = json.loads(body_bytes.decode("utf-8"))
            meter.note_openai(data)
            meter.finished = True
            return _openai_response_to_gemini(data)
    except urllib.error.HTTPError as exc:
        raw = exc.read(_MAX_UPSTREAM_ERR_BYTES).decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error", {}).get("message") or raw
        except Exception:
            detail = raw
        logger.warning("Meta AI API HTTP %s: %s", exc.code, detail[:240])
        raise HTTPException(status_code=502, detail=f"AI provider error (HTTP {exc.code})")
    except Exception:
        logger.warning("Meta AI API request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="AI provider request failed")


def _call_gemini(api_key: str, model: str, payload: dict, *, enforce_budget: bool = True) -> dict:
    with _reserve_daily_budget(enforce_budget):
        return _call_gemini_inner(api_key, model, payload)


def _call_gemini_inner(api_key: str, model: str, payload: dict) -> dict:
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
        with _metered_call(model) as meter, _open_provider(req, meter) as resp:
            body_bytes = resp.read(_MAX_UPSTREAM_JSON_BYTES + 1)
            if len(body_bytes) > _MAX_UPSTREAM_JSON_BYTES:
                raise ValueError("AI provider response exceeded size limit")
            data = json.loads(body_bytes.decode("utf-8"))
            meter.note_gemini(data)
            meter.finished = True
            return data
    except urllib.error.HTTPError as exc:
        raw = exc.read(_MAX_UPSTREAM_ERR_BYTES).decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error", {}).get("message") or raw
        except Exception:
            detail = raw
        logger.warning("Gemini API HTTP %s: %s", exc.code, detail[:240])
        raise HTTPException(status_code=502, detail=f"AI provider error (HTTP {exc.code})")
    except Exception:
        logger.warning("Gemini API request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="AI provider request failed")


def _iter_sse_json(resp):
    """Yield parsed JSON objects from an HTTP SSE response stream with strict size bounds."""
    data_lines: list[str] = []
    total_bytes = 0
    readline_fn = getattr(resp, "readline", None)
    resp_iter = None if callable(readline_fn) else iter(resp)

    while True:
        if callable(readline_fn):
            raw_line = readline_fn(_MAX_SSE_LINE_BYTES + 1)
            if not raw_line:
                break
        else:
            try:
                raw_line = next(resp_iter)
            except StopIteration:
                break
        if len(raw_line) > _MAX_SSE_LINE_BYTES:
            raise ValueError("AI provider stream line exceeded size limit")
        total_bytes += len(raw_line)
        if total_bytes > _MAX_SSE_TOTAL_BYTES:
            raise ValueError("AI provider stream exceeded total size limit")
        line = (
            raw_line.decode("utf-8", errors="replace")
            if isinstance(raw_line, (bytes, bytearray))
            else str(raw_line)
        ).rstrip("\r\n")
        if not line:
            if data_lines:
                joined = "\n".join(data_lines).strip()
                data_lines.clear()
                if joined and joined != "[DONE]":
                    try:
                        yield json.loads(joined)
                    except Exception:
                        pass
            continue
        if line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if data_lines:
        joined = "\n".join(data_lines).strip()
        if joined and joined != "[DONE]":
            try:
                yield json.loads(joined)
            except Exception:
                pass


def _stream_meta(api_key: str, model: str, payload: dict):
    """Stream OpenAI-compatible Meta Muse chat completions, yielding text deltas and final Gemini-shaped response."""
    oa_payload = _gemini_payload_to_openai(model, payload)
    oa_payload["stream"] = True
    oa_payload["stream_options"] = {"include_usage": True}
    req = urllib.request.Request(
        META_AI_API_URL,
        data=json.dumps(oa_payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    text_chunks: list[str] = []
    tc_map: dict[int, dict[str, str]] = {}
    try:
        with _metered_call(model) as meter, _open_provider(req, meter) as resp:
            for chunk in _iter_sse_json(resp):
                meter.note_openai(chunk)
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    content = delta.get("content")
                    if content:
                        text_chunks.append(content)
                        yield {"type": "text_delta", "text": content}
                    for tc in delta.get("tool_calls") or []:
                        idx = int(tc.get("index") or 0)
                        entry = tc_map.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                        if tc.get("id"):
                            entry["id"] = tc["id"]
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            entry["name"] += fn["name"]
                        if fn.get("arguments"):
                            entry["arguments"] += fn["arguments"]
            meter.finished = True
    except urllib.error.HTTPError as exc:
        raw = exc.read(_MAX_UPSTREAM_ERR_BYTES).decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error", {}).get("message") or raw
        except Exception:
            detail = raw
        logger.warning("Meta AI API stream HTTP %s: %s", exc.code, detail[:240])
        raise HTTPException(status_code=502, detail=f"AI provider error (HTTP {exc.code})")
    except Exception:
        logger.warning("Meta AI API stream request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="AI provider request failed")

    parts: list[dict[str, Any]] = []
    if text_chunks:
        parts.append({"text": "".join(text_chunks)})
    for idx in sorted(tc_map):
        tc = tc_map[idx]
        try:
            args = json.loads(tc["arguments"] or "{}")
        except Exception:
            args = {}
        fc: dict[str, Any] = {"name": tc["name"], "args": args}
        if tc["id"]:
            fc["id"] = tc["id"]
        parts.append({"functionCall": fc})
    yield {"type": "response", "data": {"candidates": [{"content": {"parts": parts}}]}}


def _stream_gemini_or_meta(api_key: str, model: str, payload: dict, *, enforce_budget: bool = True):
    """Stream text deltas from Gemini or Meta Muse and yield the final Gemini-shaped response."""
    with _reserve_daily_budget(enforce_budget):
        yield from _stream_gemini_or_meta_inner(api_key, model, payload)


def _stream_gemini_or_meta_inner(api_key: str, model: str, payload: dict):
    if _is_muse_model(model):
        yield from _stream_meta(api_key, model, payload)
        return
    safe_model = urllib.parse.quote(model, safe=".-")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{safe_model}:streamGenerateContent?alt=sse"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    parts_acc: list[dict[str, Any]] = []
    text_buf: list[str] = []
    try:
        with _metered_call(model) as meter, _open_provider(req, meter) as resp:
            for chunk in _iter_sse_json(resp):
                meter.note_gemini(chunk)
                cands = chunk.get("candidates") or []
                if not cands:
                    continue
                for p in (cands[0].get("content") or {}).get("parts") or []:
                    if not isinstance(p, dict):
                        continue
                    if "functionCall" in p:
                        parts_acc.append(p)
                    elif p.get("text") and not p.get("thought"):
                        text_buf.append(p["text"])
                        yield {"type": "text_delta", "text": p["text"]}
            meter.finished = True
    except urllib.error.HTTPError as exc:
        raw = exc.read(_MAX_UPSTREAM_ERR_BYTES).decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error", {}).get("message") or raw
        except Exception:
            detail = raw
        logger.warning("Gemini API stream HTTP %s: %s", exc.code, detail[:240])
        raise HTTPException(status_code=502, detail=f"AI provider error (HTTP {exc.code})")
    except Exception:
        logger.warning("Gemini API stream request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="AI provider request failed")

    final_parts: list[dict[str, Any]] = []
    if text_buf:
        final_parts.append({"text": "".join(text_buf)})
    final_parts.extend(parts_acc)
    yield {"type": "response", "data": {"candidates": [{"content": {"parts": final_parts}}]}}


__all__ = [
    "DEFAULT_DAILY_SPEND_LIMIT_USD",
    "DEFAULT_GEMINI_MODEL",
    "DEFAULT_MUSE_MODEL",
    "DEMO_DAILY_SPEND_LIMIT_USD",
    "DEMO_GEMINI_MODEL",
    "META_AI_API_URL",
    "_ALLOWED_MODELS",
    "_MODEL_RATES_PER_M",
    "_SLUG_RE",
    "_call_gemini",
    "_call_meta",
    "_stream_gemini_or_meta",
    "_stream_meta",
    "_default_daily_limit_usd",
    "_enforce_daily_budget",
    "_ensure_ai_daily_usage_table",
    "_estimate_call_cost_usd",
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

