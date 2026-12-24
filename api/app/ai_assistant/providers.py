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

from contextlib import contextmanager, suppress
import json
import logging
import threading
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from fastapi import HTTPException

from ..auth.config import is_demo_mode
from ..db import pool
from ..crypto import decrypt_secret
from ..env import read_env_or_file, settings as env_settings
from .. import http_client, tenancy
from ..integration_queries import saved_providers

logger = logging.getLogger(__name__)

_MAX_UPSTREAM_JSON_BYTES = 4 * 1024 * 1024
_MAX_UPSTREAM_ERR_BYTES = 65536
_MAX_SSE_LINE_BYTES = 256 * 1024
_MAX_SSE_TOTAL_BYTES = 8 * 1024 * 1024

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_MUSE_MODEL = "muse-ember-1.1"
DEMO_GEMINI_MODEL = "gemini-3.5-flash-lite"
META_AI_API_URL = env_settings.meta_ai_api_url or "https://api.meta.ai/v1/chat/completions"
DEFAULT_DAILY_SPEND_LIMIT_USD = 1.00
DEMO_DAILY_SPEND_LIMIT_USD = 1.00
# How much of the daily limit residents' questions may use. The rest is kept for staff.
PUBLIC_BUDGET_SHARE = 0.5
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


def is_muse_model(model: str) -> bool:
    return (model or "").strip().startswith("muse-")
def default_daily_limit_usd() -> float:
    raw = env_settings.ai_daily_spend_limit_usd.strip()
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return DEFAULT_DAILY_SPEND_LIMIT_USD


def parse_daily_limit(cfg: dict) -> float:
    if isinstance(cfg, dict) and "daily_spend_limit_usd" in cfg and cfg["daily_spend_limit_usd"] is not None:
        try:
            return max(0.0, float(cfg["daily_spend_limit_usd"]))
        except (TypeError, ValueError):
            pass
    return default_daily_limit_usd()


def load_provider_keys() -> tuple[str, str, str, str, str, float]:
    """Return (gemini_key, gemini_source, meta_key, meta_source, model, daily_spend_limit_usd)."""
    with pool.connection() as conn:
        by_prov = saved_providers(conn, "gemini_ai", "meta_ai")
    g_row = by_prov.get("gemini_ai")
    m_row = by_prov.get("meta_ai")
    cfg = g_row["config"] if g_row and isinstance(g_row["config"], dict) else {}
    limit = parse_daily_limit(cfg)
    demo = is_demo_mode()

    env_gemini_key = read_env_or_file("GEMINI_API_KEY")
    if g_row and g_row["enabled"] and (g_row["api_key"] or "").strip():
        gemini_key, gemini_source = decrypt_secret(g_row["api_key"].strip()), "integrations"
    elif env_gemini_key:
        gemini_key, gemini_source = env_gemini_key, "env"
    else:
        gemini_key, gemini_source = "", "none"

    env_meta_key = read_env_or_file("META_API_KEY") or read_env_or_file("META_AI_API_KEY")
    if m_row and m_row["enabled"] and (m_row["api_key"] or "").strip():
        meta_key, meta_source = decrypt_secret(m_row["api_key"].strip()), "integrations"
    elif env_meta_key:
        meta_key, meta_source = env_meta_key, "env"
    else:
        meta_key, meta_source = "", "none"

    if demo:
        model = DEMO_GEMINI_MODEL
        limit = DEMO_DAILY_SPEND_LIMIT_USD
    else:
        raw_model = (cfg.get("model") or env_settings.gemini_model or DEFAULT_GEMINI_MODEL).strip()
        if raw_model in _ALLOWED_MODELS:
            model = raw_model
        elif is_muse_model(raw_model):
            model = DEFAULT_MUSE_MODEL
        else:
            model = DEFAULT_GEMINI_MODEL

    return gemini_key, gemini_source, meta_key, meta_source, model, limit


def load_gemini_settings() -> tuple[str, str, str, float]:
    """Return (active_api_key, model, active_source, daily_spend_limit_usd)."""
    g_key, g_src, m_key, m_src, model, limit = load_provider_keys()
    if is_muse_model(model):
        return m_key, model, m_src, limit
    return g_key, model, g_src, limit


def load_gemini_config() -> tuple[str, str, str]:
    """Return (api_key, model, source)."""
    key, model, source, _ = load_gemini_settings()
    return key, model, source


def load_external_search_urls() -> list[str]:
    """Return configured external website URLs from Gemini AI integration config."""
    with pool.connection() as conn:
        row = saved_providers(conn, "gemini_ai").get("gemini_ai")
    cfg = row["config"] if row and isinstance(row["config"], dict) else {}
    raw = cfg.get("external_search_urls")
    if not isinstance(raw, list):
        return []
    return [str(u).strip() for u in raw if str(u or "").strip()]


def estimate_call_cost_usd(model: str, prompt_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = _MODEL_RATES_PER_M.get(model, (0.30, 2.50))
    return (max(0, prompt_tokens) * in_rate + max(0, output_tokens) * out_rate) / 1_000_000.0


def get_today_usage() -> tuple[float, int]:
    """Return (estimated_cost_usd, request_count) for today (UTC)."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT estimated_cost_usd, request_count FROM ai_daily_usage WHERE usage_date = CURRENT_DATE"
        ).fetchone()
    if not row:
        return 0.0, 0
    return float(row["estimated_cost_usd"] or 0.0), int(row["request_count"] or 0)


def get_today_public_spend() -> float:
    """What residents' questions have cost today (UTC). It is part of ``get_today_usage``."""
    with pool.connection() as conn:
        row = conn.execute("SELECT public_cost_usd FROM ai_daily_usage WHERE usage_date = CURRENT_DATE").fetchone()
    return float(row["public_cost_usd"]) if row else 0.0


def record_token_usage(model: str, p_tok: int, c_tok: int, min_cost_usd: float = 0.0, public: bool = False) -> None:
    cost = max(min_cost_usd, estimate_call_cost_usd(model, p_tok, c_tok))
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO ai_daily_usage (usage_date, prompt_tokens, output_tokens, request_count, estimated_cost_usd, public_cost_usd, updated_at) "
            "VALUES (CURRENT_DATE, %s, %s, 1, %s, %s, now()) "
            "ON CONFLICT (usage_date) DO UPDATE SET "
            "prompt_tokens = ai_daily_usage.prompt_tokens + EXCLUDED.prompt_tokens, "
            "output_tokens = ai_daily_usage.output_tokens + EXCLUDED.output_tokens, "
            "request_count = ai_daily_usage.request_count + 1, "
            "estimated_cost_usd = ai_daily_usage.estimated_cost_usd + EXCLUDED.estimated_cost_usd, "
            "public_cost_usd = ai_daily_usage.public_cost_usd + EXCLUDED.public_cost_usd, "
            "updated_at = now()",
            (p_tok, c_tok, cost, cost if public else 0.0),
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


def record_gemini_usage(model: str, resp: dict) -> None:
    meter = _UsageMeter()
    meter.note_gemini(resp)
    if meter.tokens is not None:
        record_token_usage(model, *meter.tokens)


@contextmanager
def _metered_call(model: str, public: bool = False):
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
            record_token_usage(model, p_tok, c_tok, 0.0 if complete else _estimate_reserve_usd(model), public)


_BUDGET_LOCK = threading.Lock()
_INFLIGHT_RESERVED_USD: dict[str, float] = {}
_INFLIGHT_PUBLIC_USD: dict[str, float] = {}  # the part of it for residents' questions
_RESERVE_ESTIMATE_USD = 0.01


def _estimate_reserve_usd(model: str) -> float:
    in_rate, out_rate = _MODEL_RATES_PER_M.get(model, (0.30, 2.50))
    est = (in_rate * 8000.0 + out_rate * 2000.0) / 1_000_000.0
    return max(_RESERVE_ESTIMATE_USD, round(est, 4))


def _inflight_tenant_key() -> str:
    return (tenancy.get_current_tenant_slug() or "default").strip().lower() or "default"


def enforce_daily_budget() -> None:
    _, _, _, limit = load_gemini_settings()
    if limit <= 0:
        return
    spent, _ = get_today_usage()
    tkey = _inflight_tenant_key()
    with _BUDGET_LOCK:
        effective = spent + _INFLIGHT_RESERVED_USD.get(tkey, 0.0)
    if effective >= limit:
        raise HTTPException(
            status_code=429,
            detail=f"Daily AI spend limit (${limit:.2f}/day) reached (today's estimated spend: ${spent:.4f}). An administrator can adjust the limit in Integrations.",
        )


def _release_reserved(held: dict[str, float], tkey: str, amount: float) -> None:
    left = max(0.0, held.get(tkey, 0.0) - amount)
    if left <= 0.0:
        held.pop(tkey, None)
    else:
        held[tkey] = left


@contextmanager
def _reserve_daily_budget(enforce: bool, public: bool = False):
    if not enforce:
        yield
        return
    _, model, _, limit = load_gemini_settings()
    if limit <= 0:
        yield
        return
    spent, _ = get_today_usage()
    public_spent = get_today_public_spend() if public else 0.0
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
        if public:
            public_inflight = _INFLIGHT_PUBLIC_USD.get(tkey, 0.0)
            if public_spent + public_inflight >= limit * PUBLIC_BUDGET_SHARE:
                raise HTTPException(status_code=429, detail="The public assistant's share of the daily AI spend limit is used up.")
            _INFLIGHT_PUBLIC_USD[tkey] = public_inflight + reserve_amt
        reserved = reserve_amt
        _INFLIGHT_RESERVED_USD[tkey] = cur_inflight + reserved
    try:
        yield
    finally:
        if reserved:
            with _BUDGET_LOCK:
                _release_reserved(_INFLIGHT_RESERVED_USD, tkey, reserved)
                if public:
                    _release_reserved(_INFLIGHT_PUBLIC_USD, tkey, reserved)


def lowercase_schema_types(schema: Any) -> Any:
    """Convert Gemini-style uppercase JSON schema types (OBJECT, STRING) to standard lowercase."""
    if isinstance(schema, list):
        return [lowercase_schema_types(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for k, v in schema.items():
        if k == "type" and isinstance(v, str):
            out[k] = v.lower()
        else:
            out[k] = lowercase_schema_types(v)
    return out


def gemini_payload_to_openai(model: str, payload: dict) -> dict:  # noqa: C901, PLR0912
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
                    "parameters": lowercase_schema_types(fd.get("parameters") or {"type": "object", "properties": {}}),
                },
            })
    fc_mode = ((payload.get("toolConfig") or {}).get("functionCallingConfig") or {}).get("mode")
    if tool_decls and fc_mode != "NONE":
        oa_payload["tools"] = tool_decls
    return oa_payload


def openai_response_to_gemini(data: dict) -> dict:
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
        except ValueError:
            args = {}
        fc: dict[str, Any] = {"name": fn.get("name") or "", "args": args}
        if tc.get("id"):
            fc["id"] = tc["id"]
        parts.append({"functionCall": fc})
    return {"candidates": [{"content": {"parts": parts}}]}


def _open_provider(req: urllib.request.Request, meter: _UsageMeter):
    try:
        return http_client.vendor_urlopen(http_client.AI, req)
    except urllib.error.HTTPError as exc:
        meter.refused = 400 <= exc.code < 500
        raise


def call_meta(api_key: str, model: str, payload: dict, public: bool = False) -> dict:
    oa_payload = gemini_payload_to_openai(model, payload)
    req = urllib.request.Request(
        META_AI_API_URL,
        data=json.dumps(oa_payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with _metered_call(model, public) as meter, _open_provider(req, meter) as resp:
            body_bytes = resp.read(_MAX_UPSTREAM_JSON_BYTES + 1)
            if len(body_bytes) > _MAX_UPSTREAM_JSON_BYTES:
                raise ValueError("AI provider response exceeded size limit")
            data = json.loads(body_bytes.decode("utf-8"))
            meter.note_openai(data)
            meter.finished = True
            return openai_response_to_gemini(data)
    except urllib.error.HTTPError as exc:
        raw = exc.read(_MAX_UPSTREAM_ERR_BYTES).decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error", {}).get("message") or raw
        except (ValueError, AttributeError):
            detail = raw
        logger.warning("Meta AI API HTTP %s: %s", exc.code, detail[:240])
        raise HTTPException(status_code=502, detail=f"AI provider error (HTTP {exc.code})") from exc
    except Exception as exc:
        logger.warning("Meta AI API request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="AI provider request failed") from exc


def call_gemini(api_key: str, model: str, payload: dict, *, enforce_budget: bool = True, public: bool = False) -> dict:
    with _reserve_daily_budget(enforce_budget, public):
        return _call_gemini_inner(api_key, model, payload, public)


def _call_gemini_inner(api_key: str, model: str, payload: dict, public: bool) -> dict:
    if is_muse_model(model):
        return call_meta(api_key, model, payload, public)
    safe_model = urllib.parse.quote(model, safe=".-")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{safe_model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    try:
        with _metered_call(model, public) as meter, _open_provider(req, meter) as resp:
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
        except (ValueError, AttributeError):
            detail = raw
        logger.warning("Gemini API HTTP %s: %s", exc.code, detail[:240])
        raise HTTPException(status_code=502, detail=f"AI provider error (HTTP {exc.code})") from exc
    except Exception as exc:
        logger.warning("Gemini API request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="AI provider request failed") from exc


def _iter_sse_json(resp):  # noqa: C901, PLR0912
    """Yield parsed JSON objects from an HTTP SSE response stream with strict size bounds."""
    data_lines: list[str] = []
    total_bytes = 0
    readline_fn = getattr(resp, "readline", None)
    resp_iter = iter(()) if callable(readline_fn) else iter(resp)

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
                    with suppress(ValueError):
                        yield json.loads(joined)
            continue
        if line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if data_lines:
        joined = "\n".join(data_lines).strip()
        if joined and joined != "[DONE]":
            with suppress(ValueError):
                yield json.loads(joined)


def _stream_meta(api_key: str, model: str, payload: dict, public: bool = False):  # noqa: C901, PLR0912
    """Stream OpenAI-compatible Meta Muse chat completions, yielding text deltas and final Gemini-shaped response."""
    oa_payload = gemini_payload_to_openai(model, payload)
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
        with _metered_call(model, public) as meter, _open_provider(req, meter) as resp:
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
        except (ValueError, AttributeError):
            detail = raw
        logger.warning("Meta AI API stream HTTP %s: %s", exc.code, detail[:240])
        raise HTTPException(status_code=502, detail=f"AI provider error (HTTP {exc.code})") from exc
    except Exception as exc:
        logger.warning("Meta AI API stream request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="AI provider request failed") from exc

    parts: list[dict[str, Any]] = []
    if text_chunks:
        parts.append({"text": "".join(text_chunks)})
    for idx in sorted(tc_map):
        tc = tc_map[idx]
        try:
            args = json.loads(tc["arguments"] or "{}")
        except ValueError:
            args = {}
        fc: dict[str, Any] = {"name": tc["name"], "args": args}
        if tc["id"]:
            fc["id"] = tc["id"]
        parts.append({"functionCall": fc})
    yield {"type": "response", "data": {"candidates": [{"content": {"parts": parts}}]}}


def stream_gemini_or_meta(api_key: str, model: str, payload: dict, *, enforce_budget: bool = True, public: bool = False):
    """Stream text deltas from Gemini or Meta Muse and yield the final Gemini-shaped response."""
    with _reserve_daily_budget(enforce_budget, public):
        yield from _stream_gemini_or_meta_inner(api_key, model, payload, public)


def _stream_gemini_or_meta_inner(api_key: str, model: str, payload: dict, public: bool):  # noqa: C901
    if is_muse_model(model):
        yield from _stream_meta(api_key, model, payload, public)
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
        with _metered_call(model, public) as meter, _open_provider(req, meter) as resp:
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
        except (ValueError, AttributeError):
            detail = raw
        logger.warning("Gemini API stream HTTP %s: %s", exc.code, detail[:240])
        raise HTTPException(status_code=502, detail=f"AI provider error (HTTP {exc.code})") from exc
    except Exception as exc:
        logger.warning("Gemini API stream request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="AI provider request failed") from exc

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
    "call_gemini",
    "call_meta",
    "stream_gemini_or_meta",
    "_stream_meta",
    "default_daily_limit_usd",
    "enforce_daily_budget",
    "estimate_call_cost_usd",
    "gemini_payload_to_openai",
    "get_today_usage",
    "is_muse_model",
    "load_external_search_urls",
    "load_gemini_config",
    "load_gemini_settings",
    "load_provider_keys",
    "lowercase_schema_types",
    "openai_response_to_gemini",
    "parse_daily_limit",
    "record_gemini_usage",
    "record_token_usage",
]
