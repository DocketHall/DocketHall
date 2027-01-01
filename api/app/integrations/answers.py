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
from .values import MailVendor


class GoogleConfigOut(Answer):
    provider: str
    enabled: bool
    has_api_key: bool
    api_key_masked: str = LEFT_OUT
    project_id: str = LEFT_OUT
    validated_at: str | None = None
    last_status: str = LEFT_OUT
    updated_by: str = LEFT_OUT
    updated_at: str | None = None
    managed: bool = LEFT_OUT


class GoogleKeyCheckedOut(Answer):
    valid: bool
    message: str
    config: GoogleConfigOut


class NotificationUserOut(Answer):
    id: int
    username: str
    has_email: bool


class IntegrationRuleOut(Answer):
    user_ids: list[int]
    extra_emails: str
    email_enabled: bool
    gavel_enabled: bool


class ModuleNotificationOut(Answer):
    module_id: str
    rules: dict[str, IntegrationRuleOut]


class PrintMailConfigOut(Answer):
    provider: str
    enabled: bool
    vendor: MailVendor = LEFT_OUT
    api_url: str = LEFT_OUT
    has_api_key: bool
    api_key_masked: str = LEFT_OUT
    has_webhook_secret: bool = LEFT_OUT
    webhook_secret_masked: str = LEFT_OUT
    from_name: str = LEFT_OUT
    from_address_line1: str = LEFT_OUT
    from_city: str = LEFT_OUT
    from_state: str = LEFT_OUT
    from_zip: str = LEFT_OUT
    address_placement: str = LEFT_OUT
    color: bool = LEFT_OUT
    last_status: str = LEFT_OUT
    updated_by: str = LEFT_OUT
    updated_at: str | None = None
    managed: bool = LEFT_OUT


class EmailConfigOut(Answer):
    provider: str
    enabled: bool
    configured: bool
    smtp_host: str = LEFT_OUT
    smtp_port: int = LEFT_OUT
    smtp_username: str = LEFT_OUT
    sender_email: str = LEFT_OUT
    has_password: bool
    password_masked: str = LEFT_OUT
    validated_at: str | None = None
    last_status: str = LEFT_OUT
    updated_by: str = LEFT_OUT
    updated_at: str | None = None
    managed: bool = LEFT_OUT


class TestEmailSentOut(Answer):
    ok: bool
    message: str
    config: EmailConfigOut
