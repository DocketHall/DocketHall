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

"""Changing the assistant's keys, model, spending limit and outside websites."""

from fastapi import HTTPException

from ..money import format_dollars
from ..audit import record_audit
from ..external_search import normalize_external_urls
from ..saved_secrets import ask_to_replace_secrets
from . import queries
from .models import AiConfigIn
from .providers import (
    _ALLOWED_MODELS,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_MUSE_MODEL,
    call_gemini,
    is_muse_model,
    load_external_search_urls,
    load_provider_keys,
)


def _require_key(key: str, message: str) -> None:
    if len(key) < 10:
        raise HTTPException(status_code=400, detail=message)


def _try_key(key: str, model: str) -> None:
    """Ask the provider for a word, so that a key that does not work is not saved."""
    call_gemini(key, model, {"contents": [{"role": "user", "parts": [{"text": "Reply with OK"}]}]}, enforce_budget=False)


def _check_keys(gemini_key: str, meta_key: str, model: str, *, new_gemini: bool, new_meta: bool) -> None:
    """Verify whichever key(s) were supplied or selected as active."""
    muse = is_muse_model(model)
    if muse or new_meta:
        _require_key(meta_key, "Meta AI API key is required")
        _try_key(meta_key, model if muse else DEFAULT_MUSE_MODEL)
    if not muse or new_gemini:
        _require_key(gemini_key, "Gemini API key is required")
        _try_key(gemini_key, DEFAULT_GEMINI_MODEL if muse else model)


def _websites(wanted: list[str] | None) -> list[str]:
    if wanted is None:
        return load_external_search_urls()
    try:
        return normalize_external_urls(wanted)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid external website URL: {exc}") from exc


def save_config(body: AiConfigIn, username: str) -> dict:
    g_key, g_src, m_key, m_src, _, existing_limit = load_provider_keys()
    model = body.model.strip() if body.model.strip() in _ALLOWED_MODELS else DEFAULT_GEMINI_MODEL
    muse = is_muse_model(model)
    new_gemini, new_meta = (body.api_key or "").strip(), (body.meta_api_key or "").strip()
    gemini_key, meta_key = new_gemini or g_key, new_meta or m_key
    if muse:
        _require_key(meta_key, f"Meta AI API key is required for {DEFAULT_MUSE_MODEL}")
    else:
        _require_key(gemini_key, "Gemini API key is required")

    limit = existing_limit if body.daily_spend_limit_usd is None else round(float(body.daily_spend_limit_usd), 2)
    websites = _websites(body.external_search_urls)
    _check_keys(gemini_key, meta_key, model, new_gemini=bool(new_gemini), new_meta=bool(new_meta))

    # A key set on the server is not lost when one is saved here.
    ask_to_replace_secrets(
        (queries.GEMINI_KEY, g_key if g_src == "integrations" else "", gemini_key),
        (queries.META_KEY, m_key if m_src == "integrations" else "", meta_key),
    )
    gemini_source = "integrations" if new_gemini else g_src
    meta_source = "integrations" if new_meta else m_src
    queries.save_settings(
        gemini_key if gemini_source == "integrations" else "",
        meta_key if meta_source == "integrations" else "",
        {"model": model, "daily_spend_limit_usd": limit, "external_search_urls": websites},
        username,
    )
    record_audit(username, "ai.configure", "ai_config", model, f"Configured AI Assistant ({model}, cap={format_dollars(limit)}/day, {len(websites)} external sites)")
    return {
        "configured": True,
        "gemini_configured": bool(gemini_key),
        "gemini_source": gemini_source,
        "meta_configured": bool(meta_key),
        "meta_source": meta_source,
        "model": model,
        "source": meta_source if muse else gemini_source,
        "daily_spend_limit_usd": limit,
        "external_search_urls": websites,
    }


def remove_config(provider: str | None, username: str) -> dict:
    """Remove one provider's key, or both."""
    queries.remove_keys(gemini=provider != "meta", meta=provider != "gemini")
    record_audit(username, "ai.clear_config", "ai_config", provider or "all", f"Removed AI Assistant key ({provider or 'all'})")
    g_key, g_src, m_key, m_src, model, _ = load_provider_keys()
    muse = is_muse_model(model)
    return {
        "configured": bool(m_key if muse else g_key),
        "gemini_configured": bool(g_key),
        "meta_configured": bool(m_key),
        "model": model,
        "source": m_src if muse else g_src,
    }
