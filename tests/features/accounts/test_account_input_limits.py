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


"""What the account forms refuse before looking anything up."""

import pytest

from tests.support.accounts import PASSWORD, make_user, user_field
from tests.support.payments import sql

LONG_EMAIL = f"{'a' * 243}@example.com"  # 255 characters


@pytest.mark.parametrize(("path", "body"), [
    ("/api/login", {"username": "a" * 255, "password": "x"}),
    ("/api/register", {"first_name": "Pat", "username": "someone", "email": LONG_EMAIL, "password": PASSWORD}),
    ("/api/password-reset/request", {"identifier": "a" * 255}),
    ("/api/password-reset/confirm", {"token": "a" * 257, "new_password": PASSWORD}),
])
def test_overlong_values_are_refused(anon_client, path, body):
    assert anon_client.post(path, json=body).status_code == 422


@pytest.mark.parametrize("email", ["not-an-email", "two@example.com,three@example.com", "line\nbreak@example.com"])
def test_registering_needs_a_real_email_address(anon_client, email):
    res = anon_client.post("/api/register", json={"first_name": "Pat", "username": "someone", "email": email, "password": PASSWORD})
    assert res.status_code == 400 and "email" in res.json()["detail"].lower()
    assert sql("SELECT count(*) FROM users WHERE username = 'someone'")[0] == 0


@pytest.mark.parametrize(("email", "status"), [("not-an-email", 400), ("a@example.com,b@example.com", 400), (LONG_EMAIL, 422)])
def test_an_administrator_cannot_save_a_bad_email_address(admin_client, email, status):
    user = make_user()
    assert admin_client.post("/api/users", json={"username": "someone", "role": "applicant", "email": email}).status_code == status
    assert admin_client.patch(f"/api/users/{user['id']}", json={"email": email}).status_code == status
    assert user_field(user["id"], "email") == user["email"]
