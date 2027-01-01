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


"""What an administrator can do to other people's accounts."""

import pytest
from psycopg.types.json import Jsonb

from tests.support.accounts import make_user, sign_in, user_field, while_changing
from tests.support.payments import ok, sql
from tests.support.platform import browser


def new_account(admin, **fields):
    return admin.post("/api/users", json={"username": "new.clerk", "role": "admin_staff", "email": "new.clerk@example.com", **fields})


def edit(admin, user, **fields):
    return admin.patch(f"/api/users/{user['id']}", json=fields)


def test_a_new_account_has_not_confirmed_its_email(admin_client):
    assert ok(new_account(admin_client), 201)["email_verified"] is False


def test_a_new_account_is_invited_to_choose_a_password(admin_client, sent_emails, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    made = ok(new_account(admin_client, first_name="Kim"), 201)
    [(to, _, body)] = sent_emails
    assert made["invited"] is True and to == ["new.clerk@example.com"]
    assert body.startswith("Hello Kim,") and "Your username is new.clerk." in body and "within 3 days" in body
    token = body.split("https://city.example/#reset=")[1].split()[0]
    sql("UPDATE password_reset_tokens SET expires_at = expires_at - interval '71 hours'")
    ok(browser().post("/api/password-reset/confirm", json={"token": token, "new_password": "Quiet-Harbor-2026"}))
    client = browser()
    ok(client.post("/api/login", json={"username": "new.clerk", "password": "Quiet-Harbor-2026"}))
    me = ok(client.get("/api/me"))
    assert me["must_change_password"] is False and user_field(made["id"], "email_verified") is True


@pytest.mark.parametrize(("address", "email"), [("", "new.clerk@example.com"), ("https://city.example", "")])
def test_a_new_account_that_cannot_be_invited_says_so(admin_client, sent_emails, monkeypatch, address, email):
    monkeypatch.setenv("APP_BASE_URL", address)
    assert ok(new_account(admin_client, email=email), 201)["invited"] is False
    assert sent_emails == []


def test_no_invitation_is_claimed_while_email_is_off(admin_client, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    assert ok(new_account(admin_client), 201)["invited"] is False


def test_changing_an_email_means_confirming_it_again(admin_client):
    user = make_user(email_verified=True)
    assert ok(edit(admin_client, user, title="Clerk", email=user["email"].upper()))["email_verified"] is True
    assert ok(edit(admin_client, user, email="other@example.com"))["email_verified"] is False


def test_an_email_belongs_to_one_account_whatever_its_case(admin_client):
    taken, user = make_user(), make_user()
    for res in (
        new_account(admin_client, email=taken["email"].upper()),
        edit(admin_client, user, email=taken["email"].upper()),
        sign_in(user["username"]).put("/api/my-account/profile", json={"email": taken["email"].upper()}),
    ):
        assert res.status_code == 409 and "mail address is already" in res.json()["detail"]


@pytest.mark.parametrize("how", ["create", "edit", "profile"])
def test_an_email_taken_a_moment_earlier_is_refused(admin_client, how):
    user = make_user()
    resident = sign_in(user["username"])
    email = "new.clerk@example.com"
    call = {
        "create": lambda: new_account(admin_client, email=email.upper()),
        "edit": lambda: edit(admin_client, user, email=email.upper()),
        "profile": lambda: resident.put("/api/my-account/profile", json={"email": email.upper()}),
    }[how]
    [res] = while_changing("INSERT INTO users (username, email, password_hash) VALUES ('first', %s, 'x')", (email,), call)
    assert res.status_code == 409 and "mail address is already" in res.json()["detail"]


def test_a_username_taken_a_moment_earlier_is_refused_whatever_its_case(admin_client):
    [res] = while_changing(
        "INSERT INTO users (username, password_hash) VALUES ('New.Clerk', 'x')", (), lambda: new_account(admin_client)
    )
    assert res.status_code == 409 and res.json()["detail"] == "Username already exists"


def test_a_new_role_drops_permissions_granted_for_the_old_one(admin_client):
    user = make_user("admin_staff", permissions=Jsonb(["permits.manage"]))
    assert ok(edit(admin_client, user, role="admin_staff"))["permissions"] == ["permits.manage"]
    assert ok(edit(admin_client, user, role="read_only"))["permissions"] == []
    assert ok(edit(admin_client, user, role="applicant", permissions=["blog.manage"]))["permissions"] == ["blog.manage"]


def test_an_administrator_cannot_be_deleted_or_demoted(admin_client):
    other = make_user("admin")
    assert admin_client.delete(f"/api/users/{other['id']}").status_code == 400
    assert edit(admin_client, other, role="read_only").status_code == 400
    assert user_field(other["id"], "role") == "admin"


@pytest.mark.parametrize("how", ["delete", "demote", "reset the password"])
def test_someone_made_an_administrator_a_moment_earlier_is_protected(admin_client, how):
    user = make_user("admin_staff")
    call = {
        "delete": lambda: admin_client.delete(f"/api/users/{user['id']}"),
        "demote": lambda: edit(admin_client, user, role="read_only"),
        "reset the password": lambda: admin_client.post(f"/api/users/{user['id']}/reset-password"),
    }[how]
    [res] = while_changing("UPDATE users SET role = 'admin' WHERE id = %s", (user["id"],), call)
    assert res.status_code == (403 if how == "reset the password" else 400)
    assert user_field(user["id"], "role") == "admin"


def test_the_last_active_administrator_cannot_be_disabled(api_client, support_account):
    support = sign_in(**support_account)
    last = {"id": sql("SELECT id FROM users WHERE role = 'admin'")[0]}
    res = edit(support, last, is_active=False)
    assert res.status_code == 400 and "last active administrator" in res.json()["detail"]
    make_user("admin")
    ok(edit(support, last, is_active=False))


def test_two_administrators_cannot_both_be_disabled_at_once(api_client, support_account):
    support = sign_in(**support_account)
    first = {"id": sql("SELECT id FROM users WHERE role = 'admin'")[0]}
    second = make_user("admin")
    [res] = while_changing("UPDATE users SET is_active = FALSE WHERE id = %s", (first["id"],), lambda: edit(support, second, is_active=False))
    assert res.status_code == 400
    assert sql("SELECT count(*) FROM users WHERE role = 'admin' AND is_active")[0] == 1


@pytest.mark.parametrize("role", ["admin", "admin_staff", "non_admin_staff", "applicant"])
def test_nobody_sees_bills_for_an_email_they_have_not_confirmed(admin_client, role):
    user = make_user(role)
    ok(admin_client.post("/api/payments/bills", json={
        "bill_type": "citation", "payer_name": "Pat Payer", "payer_email": user["email"], "description": "Parking", "amount_due": "$45.00"}), 201)
    client = sign_in(user["username"])
    assert ok(client.get("/api/my-account/summary"))["bills"] == []
    sql("UPDATE users SET email_verified = TRUE WHERE id = %s", user["id"])
    assert len(ok(client.get("/api/my-account/summary"))["bills"]) == 1


def test_disabling_an_account_ends_its_sessions_for_good(admin_client):
    user = make_user("admin_staff")
    client = sign_in(user["username"])
    ok(edit(admin_client, user, title="Clerk"))
    ok(client.get("/api/me"))  # other changes do not sign anyone out
    ok(edit(admin_client, user, is_active=False))
    ok(edit(admin_client, user, is_active=True))
    assert client.get("/api/me").status_code == 401


def test_an_edit_that_changes_nothing_is_refused_and_not_recorded(admin_client):
    res = edit(admin_client, make_user())
    assert res.status_code == 400 and "No fields" in res.json()["detail"]
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'user.updated'")[0] == 0


def test_a_new_password_goes_to_the_account_it_was_asked_for(admin_client):
    for user in (make_user("admin_staff"), make_user("admin_staff")):
        earlier = sign_in(user["username"])
        given = ok(admin_client.post(f"/api/users/{user['id']}/reset-password"))
        assert (given["id"], given["username"]) == (user["id"], user["username"])
        assert earlier.get("/api/me").status_code == 401
        sign_in(user["username"], given["generated_password"])


def test_an_administrators_password_is_not_reset_by_another(admin_client):
    make_user("admin_staff")
    other = make_user("admin")
    assert admin_client.post(f"/api/users/{other['id']}/reset-password").status_code == 403
    assert user_field(other["id"], "password_hash") == other["password_hash"]
    assert admin_client.post("/api/users/99999999/reset-password").status_code == 404


def test_an_administrator_may_edit_but_not_disable_their_own_account(admin_client):
    me = {"id": ok(admin_client.get("/api/me"))["id"]}
    make_user("admin")  # so that they are not the last one
    assert ok(edit(admin_client, me, title="Clerk"))["title"] == "Clerk"
    refused = edit(admin_client, me, is_active=False)
    assert refused.status_code == 400 and "your own account" in refused.json()["detail"]
    assert user_field(me["id"], "is_active") is True


def test_nobody_is_given_every_permission_by_name(admin_client):
    """"*" stands for everything an administrator may do, and is no permission to hand out."""
    user = make_user("admin_staff")
    for res in (new_account(admin_client, permissions=["*"]), edit(admin_client, user, permissions=["*"])):
        assert res.status_code == 400 and "Not a permission" in res.json()["detail"]


@pytest.mark.parametrize("how", ["staff", "themselves"])
@pytest.mark.parametrize(("confirmed", "email", "told"), [
    (True, "new.home@example.com", True), (False, "new.home@example.com", False), (True, "same", False),
])
def test_the_address_an_account_had_is_warned(admin_client, sent_emails, how, confirmed, email, told):
    user = make_user(email_verified=confirmed)
    sent = {"email": user["email"].upper() if email == "same" else email}
    if how == "staff":
        ok(edit(admin_client, user, title="Clerk", **sent))
    else:
        ok(sign_in(user["username"]).put("/api/my-account/profile", json={"title": "Clerk", **sent}))
    warned = [to for to, subject, _ in sent_emails if subject == "Your account's email address was changed"]
    assert warned == ([[user["email"]]] if told else [])
