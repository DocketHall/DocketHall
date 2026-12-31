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

"""What the endpoints in this folder answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ..answers import LEFT_OUT, Answer
from .values import (AiKeySource)


class AssistantActionOut(Answer):
    tool: str = LEFT_OUT
    summary: str
    route: str = LEFT_OUT


class ConfirmedActionsOut(Answer):
    reply: str
    actions: list[AssistantActionOut]


class AiStatusOut(Answer):
    enabled: bool
    configured: bool
    gemini_configured: bool
    gemini_source: AiKeySource
    meta_configured: bool
    meta_source: AiKeySource
    can_configure: bool
    allowed_tools_count: int
    model: str
    source: AiKeySource
    available_models: list[str]
    daily_spend_limit_usd: float
    today_spend_usd: float
    today_requests: int
    budget_remaining_usd: float | None
    external_search_urls: list[str]


class AiSettingsOut(Answer):
    configured: bool
    gemini_configured: bool
    gemini_source: AiKeySource
    meta_configured: bool
    meta_source: AiKeySource
    model: str
    source: AiKeySource
    daily_spend_limit_usd: float
    external_search_urls: list[str]


class AiDisabledOut(Answer):
    configured: bool
    gemini_configured: bool
    meta_configured: bool
    model: str
    source: AiKeySource
