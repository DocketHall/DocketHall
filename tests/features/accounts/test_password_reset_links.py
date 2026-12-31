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


"""Forgotten passwords: who is sent a link, and what a link can do."""

import re

import pytest

from tests.support.accounts import browser, make_user, request_to, sign_in, while_changing
from tests.support.mailbox import working_mail
from tests.support.outbox import deliver
from tests.support.payments import ok, sql

NEW = "Another-Long-Secret-7"


@pytest.fixture(autouse=True)
def fresh_limits():
    from app.limits.rate_limit import rate_limiter

    rate_limiter.reset()
    yield
    rate_limiter.reset()


def ask(name):
    return ok(browser().post("/api/password-reset/request", json={"identifier": name}))


def link_in(message):
    return re.search(r"/#reset=([\w-]+)", message[2]).group(1)


def use(token, password=NEW):
    return browser().post("/api/password-reset/confirm", json={"token": token, "new_password": password})


@pytest.fixture()
def link(api_client, sent_emails):
    """Makes an account and returns it with a link sent to it."""
    def make(role="applicant", **fields):
        user = make_user(role, **fields)
        ask(user["username"])
        assert sent_emails[-1][0] == [user["email"]]
        return user, link_in(sent_emails[-1])
    return make


def test_a_link_sets_the_password_once_and_ends_every_session(link):
    user, token = link()
    signed_in = sign_in(user["username"])
    ok(use(token))
    assert signed_in.get("/api/me").status_code == 401
    sign_in(user["username"], NEW)
    assert use(token, "Yet-Another-Secret-8").status_code == 400


def problem(token):
    answer = ok(browser().post("/api/password-reset/check", json={"token": token}))
    # Nothing about whose link it is. Only a link that works says how long the password must be.
    assert list(answer) == (["problem"] if answer["problem"] else ["problem", "min_length"])
    return answer["problem"]


@pytest.mark.parametrize(("role", "length"), [("applicant", 8), ("admin_staff", 12), ("council_member", 12)])
def test_a_link_says_how_long_the_password_must_be(link, role, length):
    _, token = link(role)
    assert ok(browser().post("/api/password-reset/check", json={"token": token})) == {"problem": "", "min_length": length}
    assert use(token, "Zq7-" + "x" * (length - 5)).status_code == 400
    ok(use(token, "Zq7-" + "x" * (length - 4)))


GONE = "This password reset link has expired or no longer works."


def test_opening_a_link_says_whether_it_works_and_does_not_use_it_up(link):
    _, token = link()
    assert [problem(token), problem(f" {token} ")] == ["", ""]
    ok(use(token))
    assert problem(token) == "This password reset link has already been used."
    assert problem("no-such-link") == GONE


@pytest.mark.parametrize("change", [
    "UPDATE password_reset_tokens SET expires_at = now() - interval '1 second' WHERE user_id = %s",
    "UPDATE users SET is_active = FALSE WHERE id = %s",
    "UPDATE users SET email = 'moved@example.com' WHERE id = %s",
    "DELETE FROM password_reset_tokens WHERE user_id = %s",
])
def test_a_link_that_stopped_working_says_so_when_opened(link, change):
    user, token = link()
    sql(change, user["id"])
    assert problem(token) == GONE
    assert use(token).status_code == 400


def test_a_link_still_opens_when_only_the_case_of_the_email_changed_or_none_was_kept(link):
    user, token = link()
    sql("UPDATE users SET email = UPPER(email) || ' ' WHERE id = %s", user["id"])
    assert problem(token) == ""
    sql("UPDATE password_reset_tokens SET email = '' WHERE user_id = %s", user["id"])
    assert problem(token) == ""


def test_opening_a_link_often_leaves_the_tries_at_a_password(link):
    from app.limits.rate_limit import match_rate_limit_rule

    checking, choosing = (match_rate_limit_rule("POST", f"/api/password-reset/{step}") for step in ("check", "confirm"))
    assert checking == ("/api/password-reset/check", 20, 300) and choosing == ("/api/password-reset", 5, 300)


def test_a_password_set_with_a_link_is_the_persons_own(link):
    """Nobody is asked to replace it, as they would be with a first password."""
    user, token = link(is_default_password=True)
    ok(use(token))
    assert ok(sign_in(user["username"], NEW).get("/api/me"))["is_default_password"] is False


def test_two_people_using_a_link_at_once_cannot_both_succeed(link):
    from app.auth.config import session_token_hash

    _, token = link()
    answers = while_changing(
        "SELECT 1 FROM password_reset_tokens WHERE token_hash = %s FOR UPDATE", (session_token_hash(token),),
        lambda: use(token, "First-Persons-Secret-1"), lambda: use(token, "Second-Persons-Secret-2"),
    )
    assert sorted(a.status_code for a in answers) == [200, 400]


@pytest.mark.parametrize(("role", "password", "words"), [
    ("applicant", "password123", "too common"),
    ("applicant", "Oakridge-Clerk", "username"),
    ("applicant", " oakridge-clerk ", "username"),
    ("admin_staff", "Short-pw-9", "at least 12"),
    ("admin", "Short-pw-9", "at least 12"),
])
def test_a_refused_password_leaves_the_link_usable(link, role, password, words):
    user, token = link(role, username="oakridge-clerk")
    refused = use(token, password)
    assert refused.status_code == 400 and words in refused.json()["detail"]
    ok(use(token))


def test_a_resident_may_choose_a_shorter_password_than_staff(link):
    _, token = link("applicant")
    ok(use(token, "Short-pw-9"))


def test_a_fourth_request_in_an_hour_sends_nothing_and_keeps_the_last_link(link, sent_emails):
    user, _ = link()
    for _ in range(3):
        assert ask(user["email"])["ok"] is True  # the answer never says that a limit was reached
    assert len(sent_emails) == 3
    ok(use(link_in(sent_emails[-1])))


def test_requests_in_one_city_do_not_use_up_anothers(link, sent_emails):
    from app.sign_in import password_routes
    from app.tenancy import tenant_context

    user, _ = link()
    for _ in range(3):
        ask(user["username"])
    sql("CREATE SCHEMA tenant_elmwood")
    for table in ("users", "password_reset_tokens"):
        sql(f"CREATE TABLE tenant_elmwood.{table} (LIKE public.{table} INCLUDING ALL)")
    sql("INSERT INTO tenant_elmwood.users SELECT * FROM public.users WHERE id = %s", user["id"])
    sent_emails.clear()
    with tenant_context("elmwood", "tenant_elmwood"):
        password_routes.request_password_reset(password_routes.PasswordResetRequestIn(identifier=user["username"]))
    assert len(sent_emails) == 1


def test_no_link_is_sent_while_the_site_has_no_address(api_client, sent_emails, monkeypatch, caplog):
    from app.sign_in import password_routes, registration
    from fastapi import Response

    monkeypatch.delenv("APP_BASE_URL", raising=False)
    user = make_user()
    password_routes.request_password_reset(password_routes.PasswordResetRequestIn(identifier=user["username"]))
    registration.register(registration.RegisterIn(first_name="Pat", email="new@example.com", password=NEW), Response(), request_to(host="localhost"))
    assert not sent_emails
    assert "could not be sent, because APP_BASE_URL is not set" in caplog.text


@pytest.mark.parametrize("origin", ["http://127.0.0.1:8080", "http://old-name.example"])
def test_a_reset_asked_for_under_another_address_links_to_the_configured_one(anon_client, monkeypatch, origin):
    waiting = working_mail(monkeypatch)
    user = make_user()
    host = origin.removeprefix("http://")
    ok(anon_client.post("/api/password-reset/request", json={"identifier": user["username"]}, headers={"Host": host, "Origin": origin}))
    [(_, _, body)] = waiting()
    assert "\nhttps://city.example/#reset=" in body and host not in body


def test_another_site_cannot_use_the_reset_form(anon_client, monkeypatch):
    waiting = working_mail(monkeypatch)
    user = make_user()
    refused = anon_client.post("/api/password-reset/request", json={"identifier": user["username"]}, headers={"Origin": "http://evil.example"})
    assert refused.status_code == 403 and waiting() == []


def test_a_reset_without_outgoing_email_answers_the_same_and_is_logged(anon_client, caplog):
    user = make_user()
    answers = [ok(anon_client.post("/api/password-reset/request", json={"identifier": name})) for name in (user["username"], "nobody-here")]
    assert answers[0] == answers[1]
    assert caplog.text.count("could not be sent, because outgoing email is not set up") == 1


def test_a_reset_the_mail_server_refuses_is_logged_and_shown_to_staff(admin_client, anon_client, monkeypatch, caplog):
    def refuse(*_args, **_kwargs):
        raise OSError("connection refused")

    working_mail(monkeypatch)
    monkeypatch.setattr("app.messages.mail_server.send_smtp_mail", refuse)
    user = make_user()
    ok(anon_client.post("/api/password-reset/request", json={"identifier": user["username"]}))
    assert sql("SELECT expires_at - created_at <= interval '30 minutes' FROM core_outbox")[0] is True
    deliver()
    assert "failed, attempt 1: Could not send the email (OSError)" in caplog.text
    sql("UPDATE core_outbox SET expires_at = now()")
    deliver()
    [item] = [i for i in ok(admin_client.get("/api/notifications/pending"))["items"] if i["key"].startswith("mail-")]
    assert (item["title"], item["detail"]) == ("1 email could not be sent", "Could not send the email (OSError)")


def test_an_account_without_an_email_is_sent_nothing(api_client, sent_emails):
    user = make_user(email="")
    ask(user["username"])
    assert sent_emails == []
    assert sql("SELECT count(*) FROM password_reset_tokens WHERE user_id = %s", user["id"])[0] == 0


def test_each_link_opens_only_the_account_it_was_sent_for(link):
    (first, to_first), (second, to_second) = link(), link()
    ok(use(to_second))
    sign_in(second["username"], NEW)
    sign_in(first["username"])
    ok(use(to_first, "Yet-Another-Secret-8"))
    sign_in(first["username"], "Yet-Another-Secret-8")
