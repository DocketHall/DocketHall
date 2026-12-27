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

"""A backup file may be passed around, so it holds no passwords and no working unsubscribe links."""

import io
import json
import zipfile

from tests.support.payments import sql
from tests.support.website import subscribe
from tests.support.questions import agree


def test_a_backup_holds_no_integration_secrets_or_subscriber_tokens(admin_client):
    from app.db import pool

    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES "
        "('example_crm', TRUE, '{\"host\": \"crm.example.com\", \"client_secret\": \"hunter2\"}')")
    for email in ("pat@example.com", "sam@example.com"):
        subscribe("notices", email)
    archive = admin_client.get("/api/backup/export").content
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        saved = {r["provider"]: r["config"] for r in json.loads(z.read("data/core_integrations.json"))}
        people = json.loads(z.read("data/public_subscriptions.json"))
    assert saved["example_crm"] == {"host": "crm.example.com", "client_secret": ""}
    assert [(p["email"], p["token"]) for p in people] == [("pat@example.com", ""), ("sam@example.com", "")]

    # Restoring gives each subscriber a new working link.
    res = agree(admin_client, "POST", "/api/backup/import", files={"file": ("b.zip", archive, "application/zip")})
    assert res.status_code == 200, res.text
    with pool.connection() as conn:
        tokens = [r[0] for r in conn.execute("SELECT token FROM public_subscriptions").fetchall()]
    assert len(set(tokens)) == 2
    assert all(len(t) >= 24 for t in tokens)
