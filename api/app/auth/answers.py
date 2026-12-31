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

from ..answers import Answer
from .values import AccessMode, TokenStatus


class AvailableScopeOut(Answer):
    key: str
    label: str


class AccessTokenOut(Answer):
    id: int
    name: str
    token_prefix: str
    scopes: list[str]
    access_mode: AccessMode
    status: TokenStatus
    created_at: str | None
    expires_at: str | None
    last_used_at: str | None
    last_used_ip: str
    revoked_at: str | None


class MyTokensOut(Answer):
    tokens: list[AccessTokenOut]
    available_scopes: list[AvailableScopeOut]
    max_tokens: int
    default_expiry_days: int
    max_expiry_days: int


class NewAccessTokenOut(Answer):
    token: AccessTokenOut
    secret: str


class TokensRevokedOut(Answer):
    ok: bool
    revoked: int


class AdminAccessTokenOut(Answer):
    id: int
    name: str
    token_prefix: str
    scopes: list[str]
    access_mode: AccessMode
    status: TokenStatus
    created_at: str | None
    expires_at: str | None
    last_used_at: str | None
    last_used_ip: str
    revoked_at: str | None
    user_id: int
    username: str
    user_email: str
    user_role: str
    user_active: bool


class AdminTokensOut(Answer):
    tokens: list[AdminAccessTokenOut]
