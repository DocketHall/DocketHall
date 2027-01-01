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

"""What the assistant's requests hold, and what its public status answers.

Only the fields listed in ``PublicAiStatusOut`` are sent to residents; see ``app.answers``.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator

from ..answers import PublicAnswer
from ..values.bounded_types import validate_jsonb_payload
from .providers import DEFAULT_GEMINI_MODEL


class PublicAiStatusOut(PublicAnswer):
    enabled: bool
    configured: bool
    external_search_urls: list[str]


class AiConfigIn(BaseModel):
    api_key: str | None = Field(default=None, max_length=300)
    meta_api_key: str | None = Field(default=None, max_length=300)
    model: str = Field(default=DEFAULT_GEMINI_MODEL, max_length=100)
    daily_spend_limit_usd: float | None = Field(default=None, ge=0, le=10000, allow_inf_nan=False)
    external_search_urls: list[Annotated[str, Field(max_length=500)]] | None = Field(default=None, max_length=20)


class AiHistoryMsg(BaseModel):
    role: Literal["user", "model"]
    text: str = Field(..., max_length=2000)


class AiPageContextIn(BaseModel):
    route: str = Field(default="", max_length=200)
    title: str = Field(default="", max_length=120)


class AiCommandIn(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=2000)
    history: list[AiHistoryMsg] = Field(default_factory=list, max_length=20)
    page_context: AiPageContextIn | None = None


class AiPendingActionIn(BaseModel):
    tool: str = Field(..., max_length=100)
    args: dict[str, Any] = Field(default_factory=dict, max_length=50)
    confirm_token: str = Field(..., min_length=16, max_length=256)

    @field_validator("args")
    @classmethod
    def _bound_args(cls, v: Any) -> Any:
        return validate_jsonb_payload(v, max_bytes=32 * 1024)


class AiConfirmIn(BaseModel):
    pending_actions: list[AiPendingActionIn] = Field(..., min_length=1, max_length=50)
