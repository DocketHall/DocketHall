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
from ..people.saved_contact import SavedAddressOut


class EmailVerifiedOut(Answer):
    ok: bool
    username: str
    email: str
    email_verified: bool


class ReauthenticatedOut(Answer):
    reauthenticated: bool
    expires_in_seconds: int


class MeOut(Answer):
    id: int
    username: str
    role: str
    email: str
    first_name: str
    last_name: str
    is_default_password: bool
    must_change_password: bool
    email_verified: bool = LEFT_OUT
    is_platform_support: bool
    permissions: list[str]
    session_expires_at: str
    phone: str = LEFT_OUT
    addresses: list[SavedAddressOut] = LEFT_OUT
    totp_enabled: bool = LEFT_OUT
    managed_hosting: bool
    can_manage_infra: bool
    does_staff_work: bool
    uses_staff_assistant: bool
    has_workspace: bool
    browses_as_resident: bool
    min_password_length: int
    personal_access_tokens_enabled: bool
    auth_method: str = LEFT_OUT
    token_id: int = LEFT_OUT
    token_name: str = LEFT_OUT
    token_prefix: str = LEFT_OUT
    token_access_mode: str = LEFT_OUT
    token_scopes: list[str] = LEFT_OUT
    mcp_allowed: bool = LEFT_OUT


class SessionExtendedOut(Answer):
    ok: bool
    session_expires_at: str


class TotpSetupOut(Answer):
    secret: str
    otpauth_uri: str
    qr_svg: str


class TotpStateOut(Answer):
    totp_enabled: bool
