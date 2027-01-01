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

"""What the settings screens show of a password or key that is saved."""

import pytest

from tests.support.payments import ok, sql


@pytest.mark.parametrize(("key", "shown"), [
    ("", ""), ("abcd1234", "••••••••"), ("abcd-efgh-ijkl-1234", "••••••••"),
    ("abcd-efgh-ijkl-12345", "abcd••••••••2345"),
    ("sk_live_0123456789abcdef", "sk_l••••••••cdef"),
])
def test_only_a_long_key_shows_its_ends(key, shown):
    from app.integrations import mask_key

    assert mask_key(key) == shown


def test_no_part_of_the_email_password_is_shown(admin_client):
    from app.credentials.crypto import encrypt_secret

    password = "a-very-long-mailbox-password"
    sql("INSERT INTO core_integrations (provider, enabled, api_key, project_id, config) VALUES ('gmail_smtp', TRUE, %s, '', '{}') "
        "ON CONFLICT (provider) DO UPDATE SET api_key = EXCLUDED.api_key", encrypt_secret(password))
    res = admin_client.get("/api/integrations/email")
    assert ok(res)["password_masked"] == "••••••••"
    assert password[:4] not in res.text
