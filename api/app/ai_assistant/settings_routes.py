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

"""The settings screen: the provider's keys, the model, the spending limit and today's use."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from ..auth.config import is_demo_mode, require_not_demo_mode
from ..auth.sessions import is_full_admin, require_infra_admin, require_recent_reauth
from ..env import is_managed_hosting
from ..registry import is_module_enabled
from . import provider_settings
from .access import require_ai_module_enabled, require_ai_user
from .catalog import allowed_tools_for_user
from .models import AiConfigIn
from .providers import (
    _ALLOWED_MODELS,
    DEMO_GEMINI_MODEL,
    get_today_usage,
    is_muse_model,
    load_external_search_urls,
    load_provider_keys,
)
from .answers import AiDisabledOut, AiSettingsOut, AiStatusOut

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/status", response_model=AiStatusOut, response_model_exclude_unset=True)
def get_ai_status(user: dict = Depends(require_ai_user)):
    g_key, g_src, m_key, m_src, model, limit = load_provider_keys()
    active_key = m_key if is_muse_model(model) else g_key
    active_source = m_src if is_muse_model(model) else g_src
    today_spend, today_requests = get_today_usage()
    remaining = round(max(0.0, limit - today_spend), 6) if limit > 0 else None
    demo = is_demo_mode()
    is_infra = is_full_admin(user) and (not is_managed_hosting() or bool(user.get("is_platform_support")))
    return {
        "enabled": is_module_enabled("ai_assistant"),
        "configured": bool(active_key),
        "gemini_configured": bool(g_key),
        "gemini_source": g_src,
        "meta_configured": bool(m_key),
        "meta_source": m_src,
        "can_configure": (False if demo else is_infra),
        "allowed_tools_count": len(allowed_tools_for_user(user)),
        "model": model,
        "source": active_source,
        "available_models": ([DEMO_GEMINI_MODEL] if demo else list(_ALLOWED_MODELS)),
        "daily_spend_limit_usd": limit,
        "today_spend_usd": round(today_spend, 6),
        "today_requests": today_requests,
        "budget_remaining_usd": remaining,
        "external_search_urls": ([] if demo else load_external_search_urls()),
    }


@router.put("/config", response_model=AiSettingsOut, response_model_exclude_unset=True)
def save_ai_config(
    body: AiConfigIn,
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    # audit-exempt: provider_settings.save_config calls record_audit()
    require_ai_module_enabled()
    require_not_demo_mode("Configuring AI Assistant keys")
    return provider_settings.save_config(body, user["username"])


@router.delete("/config", response_model=AiDisabledOut, response_model_exclude_unset=True)
def delete_ai_config(
    provider: Annotated[Literal["gemini", "meta"] | None, Query()] = None,
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    # audit-exempt: provider_settings.remove_config calls record_audit()
    require_ai_module_enabled()
    require_not_demo_mode("Removing AI Assistant keys")
    return provider_settings.remove_config(provider, user["username"])
