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

"""Sends the messages that are waiting, as the background dispatcher would."""

import json

from fastapi.testclient import TestClient

from tests.support.payments import sql


def deliver_after_requests(monkeypatch) -> None:
    """Send what each request saved as soon as it has answered."""
    original = TestClient.request

    def request(self, *args, **kwargs):
        response = original(self, *args, **kwargs)
        deliver()
        return response

    monkeypatch.setattr(TestClient, "request", request)


def deliver() -> int:
    from app.messages import outbox
    from app.tenancy import tenant_context

    with tenant_context("default", "public"):
        return outbox.dispatch_due()


def waiting_mail() -> list[tuple[str, str, str]]:
    """The (address, subject, body) of every email that waits to be sent, oldest first."""
    from app.credentials.crypto import decrypt_secret

    from app.db import pool

    with pool.connection() as conn:
        found = conn.execute("SELECT payload FROM core_outbox WHERE kind = 'email' ORDER BY id").fetchall()
    return [(m["to"][0], m["subject"], m["body"]) for m in (json.loads(decrypt_secret(r["payload"])) for r in found)]


def make_due() -> None:
    """Let a message that is waiting to be retried go now."""
    sql("UPDATE core_outbox SET next_attempt_at = now()")


def mail_settings(sender: str = "city@example.com") -> None:
    from app.credentials.crypto import encrypt_secret

    sql("INSERT INTO core_integrations (provider, enabled, api_key, project_id) VALUES ('gmail_smtp', TRUE, %s, %s) "
        "ON CONFLICT (provider) DO UPDATE SET enabled = TRUE, api_key = EXCLUDED.api_key, project_id = EXCLUDED.project_id",
        encrypt_secret("app-password"), sender)
