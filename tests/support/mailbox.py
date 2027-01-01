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

"""Reading the mail that is waiting to be sent."""

import json

from tests.support.outbox import mail_settings


def working_mail(monkeypatch):
    """Outgoing email set up. Returns a reader of the (address, subject, body) of what waits, oldest first."""
    from app.credentials.crypto import decrypt_secret
    from app.db import pool

    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    mail_settings()

    def waiting():
        with pool.connection() as conn:
            found = conn.execute("SELECT payload FROM core_outbox WHERE kind = 'email' ORDER BY id").fetchall()
        return [(m["to"][0], m["subject"], m["body"]) for m in (json.loads(decrypt_secret(r["payload"])) for r in found)]

    return waiting
