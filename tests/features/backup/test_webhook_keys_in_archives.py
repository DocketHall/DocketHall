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

"""A backup can be handed around, so it must not carry the keys that sign messages to other systems."""

import io
import json
import zipfile

from tests.support.payments import sql


def test_a_backup_leaves_out_webhook_signing_keys(admin_client):
    sql("INSERT INTO outbound_webhooks (name, target_url, secret, events) VALUES ('CRM', 'https://crm.example.com/hook', 'hunter2', '[]')")
    archive = admin_client.get("/api/backup/export").content
    assert archive[:2] == b"PK"
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        saved = json.loads(z.read("data/outbound_webhooks.json"))
    assert [(w["name"], w["secret"]) for w in saved] == [("CRM", "")]
