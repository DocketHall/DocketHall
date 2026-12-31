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


"""What an administrator is told when a change to the list of users is refused, and what a change leaves alone."""

import pytest

from tests.support.accounts import make_user, sign_in
from tests.support.payments import ok, sql


def admin_id():
    return sql("SELECT id FROM users WHERE username = 'admin'")[0]


def add(admin, **fields):
    return admin.post("/api/users", json={"role": "applicant", **fields})


def refused(res, status, words):
    assert res.status_code == status, res.text
    assert words in res.text


def test_a_new_password_is_fourteen_characters_long():
    from app.accounts.users import generate_password

    assert len(generate_password()) == 14


def test_the_list_of_users_is_paged_without_leaving_anyone_out(admin_client):
    for _ in range(3):
        make_user()
    res = admin_client.get("/api/users?limit=2")
    assert len(ok(res)) == 2
    assert (res.headers["X-Has-More"], res.headers["X-Next-Offset"]) == ("true", "2")


@pytest.mark.parametrize(("username", "words"), [
    ("", "Username or email address is required"),
    ("two words", "Username must be 2-64 characters"),
    ("x", "Username must be 2-64 characters"),
])
def test_an_account_needs_a_plain_name(admin_client, username, words):
    refused(add(admin_client, username=username), 400, words)


@pytest.mark.parametrize(("username", "status"), [("ab", 201), ("a" * 64, 201), ("a", 400), ("a" * 65, 400), ("pat\n", 201), ("pät", 400)])
def test_signing_up_and_being_added_take_the_same_usernames(admin_client, anon_client, username, status):
    answers = [
        add(admin_client, username=username),
        anon_client.post("/api/register", json={"first_name": "Pat", "username": username, "email": "pat@example.com", "password": "TestPassword123!"}),
    ]
    if status == 400:
        assert [a.json()["detail"] for a in answers] == [[{
            "loc": ["body", "username"], "msg": "Username must be 2-64 characters (letters, digits, ., _, -)", "type": "value_error",
        }]] * 2
    else:
        assert answers[0].status_code == 201, answers[0].text


def test_the_support_accounts_name_cannot_be_taken(admin_client, monkeypatch):
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", "platformops")
    res = add(admin_client, username="PlatformOps")
    assert (res.status_code, res.json()["detail"][0]["msg"]) == (400, "Username is reserved")


def test_adding_someone_twice_by_email_says_the_address_is_taken(admin_client, sent_emails):
    ok(add(admin_client, email="twice@example.org"), 201)
    refused(add(admin_client, email="twice@example.org"), 409, "Email address is already registered")


def test_no_confirmation_is_sent_without_an_address_to_open_it_at(api_client, sent_emails, monkeypatch):
    from app.accounts import users

    monkeypatch.delenv("APP_BASE_URL", raising=False)
    user = users.create_user(
        users.CreateUserIn(username="no.link", role="applicant", email="no.link@example.com"),
        {"id": admin_id(), "username": "admin", "role": "admin"},
    )
    assert sent_emails == []
    assert sql("SELECT count(*) FROM email_verification_tokens WHERE user_id = %s", user["id"])[0] == 0


def test_an_administrator_is_told_why_they_cannot_change_or_remove_themselves(admin_client):
    refused(admin_client.patch(f"/api/users/{admin_id()}", json={"role": "read_only"}), 400, "Cannot change your own role")
    refused(admin_client.delete(f"/api/users/{admin_id()}"), 400, "Cannot remove your own account")


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_an_account_that_does_not_exist_is_not_found(admin_client, method):
    body = {"title": "Clerk"} if method == "PATCH" else None
    refused(admin_client.request(method, "/api/users/999999", json=body), 404, "User not found")


def test_another_active_person_does_not_make_the_last_administrator_replaceable(api_client, support_account):
    make_user("admin_staff")
    support = sign_in(**support_account)
    refused(support.patch(f"/api/users/{admin_id()}", json={"is_active": False}), 400, "last active administrator")


def test_an_address_nobody_has_can_be_given_although_others_have_addresses(admin_client):
    make_user()
    user = make_user()
    assert ok(admin_client.patch(f"/api/users/{user['id']}", json={"email": "unused@example.com"}))["email"] == "unused@example.com"


def test_a_taken_address_is_named_before_whose_address_it_is(admin_client):
    taken, other_admin = make_user(), make_user("admin")
    refused(admin_client.patch(f"/api/users/{other_admin['id']}", json={"email": taken["email"]}), 409, "already registered")


def test_changing_a_title_keeps_the_links_that_were_sent(admin_client):
    from app.auth import session_queries
    from app.auth.sessions import issue_email_verification_token
    from app.db import pool
    from app.sign_in.password_routes import PASSWORD_RESET_TTL

    user = make_user()
    with pool.connection() as conn:
        session_queries.new_reset_token(conn, user["id"], user["email"], PASSWORD_RESET_TTL)
        issue_email_verification_token(conn, user["id"], user["username"], user["email"], "http://localhost:8080")
    ok(admin_client.patch(f"/api/users/{user['id']}", json={"title": "Clerk"}))
    for table in ("password_reset_tokens", "email_verification_tokens"):
        assert sql(f"SELECT count(*) FROM {table} WHERE user_id = %s", user["id"])[0] == 1, table


def test_only_three_confirmation_emails_an_hour_go_to_one_person(admin_client, sent_emails):
    user = make_user()
    path = f"/api/users/{user['id']}/send-verification-email"
    for _ in range(3):
        ok(admin_client.post(path))
    refused(admin_client.post(path), 429, "Too many verification emails")
    assert len(sent_emails) == 3
