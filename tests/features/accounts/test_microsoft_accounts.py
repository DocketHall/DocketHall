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


"""Signing in with Microsoft: which sign-ins are believed, and which account they open."""

import base64
import hashlib
import io
import json
import re
import time
import urllib.request
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app.credentials.crypto import encrypt_secret
from tests.support.accounts import PASSWORD, browser, make_user, sign_in, user_field, while_changing
from tests.support.payments import ok, sql

TENANT = "11111111-2222-3333-4444-555555555555"
CLIENT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def b64(raw) -> str:
    raw = raw if isinstance(raw, bytes) else json.dumps(raw).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Microsoft:
    """Answers the app's calls to login.microsoftonline.com. Nothing leaves the test."""

    def __init__(self):
        self.forms, self.header, self.claims = [], {}, {}

    def urlopen(self, request, timeout=None):
        url = request if isinstance(request, str) else request.full_url
        assert url.startswith("https://login.microsoftonline.com/")
        if url.endswith("/discovery/v2.0/keys"):
            numbers = KEY.public_key().public_numbers()
            return io.BytesIO(json.dumps({"keys": [
                {"kid": "k1", "n": b64(numbers.n.to_bytes(256, "big")), "e": b64(numbers.e.to_bytes(3, "big"))}]}).encode())
        assert url.endswith("/oauth2/v2.0/token")
        self.forms.append({k: v[0] for k, v in parse_qs(request.data.decode()).items()})
        signed = f"{b64({'alg': 'RS256', 'kid': 'k1', **self.header})}.{b64(self.claims)}"
        token = f"{signed}.{b64(KEY.sign(signed.encode(), padding.PKCS1v15(), hashes.SHA256()))}"
        return io.BytesIO(json.dumps({"id_token": token}).encode())

    def start(self, client, **params):
        res = client.get("/api/auth/o365/login", params=params, follow_redirects=False)
        assert res.status_code == 302, res.text
        return {k: v[0] for k, v in parse_qs(urlsplit(res.headers["location"]).query).items()}

    def finish(self, client, asked, **claims):
        self.claims = {
            "aud": CLIENT, "tid": TENANT, "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0",
            "nonce": asked["nonce"], "exp": int(time.time()) + 300, "oid": "oid-1", "xms_edov": True, **claims,
        }
        return client.get("/api/auth/o365/callback", params={"code": "c", "state": asked["state"]}, follow_redirects=False)

    def sign_in(self, client, **claims):
        return self.finish(client, self.start(client), **claims)


@pytest.fixture()
def microsoft(monkeypatch):
    from app.sign_in import sso_oidc

    fake = Microsoft()
    monkeypatch.setattr(urllib.request, "urlopen", fake.urlopen)
    sso_oidc._JWKS_CACHE.clear()
    yield fake
    sso_oidc._JWKS_CACHE.clear()


def turn_on(admin, **settings):
    ok(admin.put("/api/integrations/o365", json={
        "enabled": True, "tenant_id": TENANT, "client_id": CLIENT, "client_secret": "s", "allowed_domains": "example.com",
        "auto_provision": False, "default_role": "non_admin_staff", **settings}))


@pytest.fixture()
def linking(admin_client, microsoft):
    """Microsoft sign-in for people who already have an account."""
    turn_on(admin_client)
    return microsoft


@pytest.fixture()
def creating(admin_client, microsoft):
    """Microsoft sign-in that also makes accounts for new people."""
    turn_on(admin_client, auto_provision=True)
    return microsoft


def signed_in_as(client):
    res = client.get("/api/me")
    return res.json()["username"] if res.status_code == 200 else None


def sent_away(client, res, reason):
    assert res.status_code == 302 and res.headers["location"] == f"/?sso_error={reason}"
    assert signed_in_as(client) is None


# ------------------------------------------------------------- which sign-ins are believed
def test_a_sign_in_code_is_tied_to_the_browser_that_asked_for_it(linking, anon_client):
    asked = linking.start(anon_client)
    linking.finish(anon_client, asked, email="nobody@example.com")
    assert asked["code_challenge_method"] == "S256"
    assert b64(hashlib.sha256(linking.forms[0]["code_verifier"].encode()).digest()) == asked["code_challenge"]


@pytest.mark.parametrize("alg", ["none", "HS256", "RS512", None])
def test_only_the_agreed_signature_type_is_accepted(linking, anon_client, alg):
    user = make_user(email_verified=True)
    linking.header = {"alg": alg}
    assert linking.sign_in(anon_client, email=user["email"]).status_code == 401
    assert signed_in_as(anon_client) is None


@pytest.mark.parametrize("claims", [{"xms_edov": False}, {"xms_edov": None}, {"email": "", "preferred_username": "pat@example.com"}])
def test_any_organization_sign_in_needs_an_email_microsoft_has_verified(admin_client, microsoft, anon_client, claims):
    turn_on(admin_client, tenant_id="common", auto_provision=True)
    assert microsoft.sign_in(anon_client, **{"email": "pat@example.com", **claims}).status_code == 403
    assert signed_in_as(anon_client) is None
    assert microsoft.sign_in(anon_client, email="pat@example.com").status_code == 302
    assert signed_in_as(anon_client) == "pat"


def test_two_factor_accounts_sign_in_with_their_password_and_code(linking, anon_client):
    user = make_user("admin", email_verified=True, totp_enabled=True, totp_secret=encrypt_secret("JBSWY3DPEHPK3PXP"))
    sent_away(anon_client, linking.sign_in(anon_client, email=user["email"]), "totp_required")


@pytest.mark.parametrize(("wanted", "lands_on"), [
    ("/app/permits?tab=open", "/app/permits?tab=open"), ("https://evil.example/", "/app"), ("//evil.example/", "/app"),
    ("/\\evil.example", "/app"), ("/%5Cevil.example", "/app"), ("/a\r\nSet-Cookie: a=b", "/app"),
])
def test_signing_in_returns_only_to_pages_on_this_site(linking, anon_client, wanted, lands_on):
    user = make_user(email_verified=True)
    res = linking.finish(anon_client, linking.start(anon_client, next=wanted), email=user["email"])
    assert (res.status_code, res.headers["location"]) == (302, lands_on)


def test_microsoft_is_never_told_to_return_to_a_made_up_site(linking, admin_client, anon_client, monkeypatch):
    evil = {"host": "evil.example", "origin": "http://evil.example"}
    monkeypatch.delenv("APP_BASE_URL", raising=False)
    state = linking.start(anon_client)["state"]
    assert ok(admin_client.get("/api/integrations/o365", headers=evil))["redirect_uri"] == "/api/auth/o365/callback"
    callback = anon_client.get("/api/auth/o365/callback", params={"code": "c", "state": state}, headers=evil, follow_redirects=False)
    login = anon_client.get("/api/auth/o365/login", headers=evil, follow_redirects=False)
    for res in (callback, login):
        assert res.status_code == 400 and "APP_BASE_URL" in res.json()["detail"]
    assert not linking.forms


# ------------------------------------------------------------- which account they open
def test_a_verified_email_opens_the_account_and_keeps_it_linked(linking, anon_client):
    user = make_user("admin_staff", email_verified=True)
    linking.sign_in(anon_client, email=user["email"])
    assert signed_in_as(anon_client) == user["username"]
    later = browser()
    linking.sign_in(later, email="renamed@example.com")  # same Microsoft account
    assert signed_in_as(later) == user["username"]


@pytest.mark.parametrize(("account", "claims"), [
    ({"email_verified": False}, {}),
    ({"email_verified": True}, {"xms_edov": False}),
    ({"email_verified": True, "is_active": False}, {}),
    ({"email_verified": True, "sso_subject": f"{TENANT}:someone-else"}, {}),
    ({"email_verified": True, "sso_subject": "oid-1"}, {}),  # an ID says nothing without its tenant
])
def test_an_email_alone_does_not_open_an_account(linking, anon_client, account, claims):
    user = make_user("admin_staff", **account)
    sent_away(anon_client, linking.sign_in(anon_client, email=user["email"], **claims), "no_account")
    assert user_field(user["id"], "sso_subject") == account.get("sso_subject", "")


def test_an_account_linked_to_someone_else_a_moment_earlier_stays_theirs(linking, anon_client):
    user = make_user("admin_staff", email_verified=True)
    [res] = while_changing(
        "UPDATE users SET sso_subject = 'someone-else' WHERE id = %s", (user["id"],),
        lambda: linking.sign_in(anon_client, email=user["email"]),
    )
    sent_away(anon_client, res, "no_account")
    assert user_field(user["id"], "sso_subject") == "someone-else"


def test_linking_a_residents_account_ends_its_old_password_and_sessions(linking, anon_client):
    user = make_user(email_verified=True)
    earlier = sign_in(user["username"])
    linking.sign_in(anon_client, email=user["email"])
    assert signed_in_as(anon_client) == user["username"]
    assert signed_in_as(earlier) is None
    assert user_field(user["id"], "password_hash") != user["password_hash"]


def test_a_sign_in_that_fails_part_way_changes_nothing(linking, anon_client, monkeypatch):
    from app.sign_in import sso

    def broken(*_, **__):
        raise RuntimeError("audit log is down")

    user = make_user(email_verified=True)
    earlier = sign_in(user["username"])
    monkeypatch.setattr(sso, "record_audit", broken)
    with pytest.raises(RuntimeError):
        linking.sign_in(anon_client, email=user["email"])
    assert user_field(user["id"], "sso_subject") == ""
    assert signed_in_as(earlier) == user["username"]


# ------------------------------------------------------------- new accounts
@pytest.mark.parametrize("claim", [True, False])
def test_a_new_account_is_verified_only_if_microsoft_verified_the_email(creating, anon_client, claim):
    creating.sign_in(anon_client, email="pat@example.com", xms_edov=claim)
    me = ok(anon_client.get("/api/me"))
    assert (me["username"], me["role"], me["email_verified"]) == ("pat", "non_admin_staff", claim)


def test_new_usernames_are_plain_and_do_not_collide(creating):
    make_user(username="pat_o_neil")
    names = []
    for oid, email in (("a", "pat+o'neil@example.com"), ("b", "pat!o!neil@example.com"), ("c", "'!'@example.com")):
        client = browser()
        creating.sign_in(client, email=email, oid=oid)
        names.append(signed_in_as(client))
    assert names == ["pat_o_neil_1", "pat_o_neil_2", "user"]


@pytest.mark.parametrize("account", [
    {"role": "admin_staff"}, {"email_verified": True, "sso_subject": "someone-else"}, {"sso_subject": "someone-else"},
])
def test_an_address_another_account_uses_is_not_taken_over(creating, anon_client, account):
    user = make_user(**account)
    sent_away(anon_client, creating.sign_in(anon_client, email=user["email"].upper()), "email_conflict")
    assert sql("SELECT count(*) FROM users WHERE LOWER(email) = %s", user["email"])[0] == 1


def test_a_registration_nobody_confirmed_does_not_keep_the_owner_of_the_address_out(creating, anon_client, sent_emails):
    stranger = browser()
    ok(stranger.post("/api/register", json={"first_name": "Pat", "email": "pat@example.com", "password": PASSWORD}), 201)
    holder = ok(stranger.get("/api/me"))
    creating.sign_in(anon_client, email="pat@example.com")

    me = ok(anon_client.get("/api/me"))
    assert (me["email"], me["role"]) == ("pat@example.com", "non_admin_staff")
    assert me["id"] != holder["id"]
    # The other account goes on without the address, and cannot be mistaken for the new one.
    left = ok(stranger.get("/api/me"))
    assert (left["id"], left["email"], left["role"]) == (holder["id"], "", "applicant")
    assert left["username"] != "pat@example.com"
    assert sql("SELECT count(*) FROM email_verification_tokens WHERE user_id = %s", holder["id"])[0] == 0
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'user.email_released'")[0] == 1


def test_an_address_registered_a_moment_earlier_is_not_taken_over(creating, anon_client):
    [res] = while_changing(
        "INSERT INTO users (username, email, password_hash) VALUES ('first', 'pat@example.com', 'x')", (),
        lambda: creating.sign_in(anon_client, email="pat@example.com"),
    )
    sent_away(anon_client, res, "email_conflict")


def test_a_sign_in_page_opened_by_someone_else_does_not_sign_this_browser_in(linking, anon_client):
    asked = linking.start(browser())
    link = {"params": {"code": "c", "state": asked["state"]}, "follow_redirects": False}
    assert anon_client.get("/api/auth/o365/callback", **link).status_code == 400
    linking.start(anon_client)  # even while this browser is signing in itself
    assert anon_client.get("/api/auth/o365/callback", **link).status_code == 400
    assert linking.forms == []  # Microsoft was not even asked


def test_accounts_of_any_organization_are_linked_only_from_the_listed_domains(admin_client, microsoft, anon_client):
    pat = make_user(email="pat@oakridge.example", email_verified=True)
    turn_on(admin_client, tenant_id="organizations", allowed_domains="", auto_provision=False)
    claims = {"email": pat["email"], "email_verified": True}
    microsoft.sign_in(anon_client, **claims)
    assert signed_in_as(anon_client) is None
    turn_on(admin_client, tenant_id="organizations", allowed_domains="oakridge.example", auto_provision=False)
    microsoft.sign_in(anon_client, **claims)
    assert signed_in_as(anon_client) == pat["username"]


def test_personal_microsoft_accounts_are_not_an_organization(admin_client, microsoft, anon_client):
    pat = make_user(email="pat@oakridge.example", email_verified=True)
    personal = "9188040d-6c67-4c5b-b112-36a304b66dad"
    turn_on(admin_client, tenant_id="organizations", allowed_domains="oakridge.example", auto_provision=False)
    microsoft.sign_in(anon_client, email=pat["email"], email_verified=True, tid=personal,
                      iss=f"https://login.microsoftonline.com/{personal}/v2.0")
    assert signed_in_as(anon_client) is None


def test_an_oversized_answer_from_microsoft_is_refused(linking, anon_client, monkeypatch):
    make_user(email="pat@oakridge.example", email_verified=True)
    monkeypatch.setattr("app.sign_in.sso_oidc._MAX_OIDC_RESP_BYTES", 50)
    res = linking.sign_in(anon_client, email="pat@oakridge.example", email_verified=True)
    assert res.status_code == 401
    assert signed_in_as(anon_client) is None


# ------------------------------------------------------------- each refusal at the callback
def refused(client, res, status, words):
    assert res.status_code == status and words in res.json()["detail"], res.text
    assert signed_in_as(client) is None


def test_a_sign_in_left_too_long_is_refused(linking, anon_client):
    asked = linking.start(anon_client)
    sql("UPDATE oidc_states SET created_at = now() - interval '1 hour'")
    refused(anon_client, linking.finish(anon_client, asked, email="pat@example.com"), 400, "Expired OIDC state")
    assert linking.forms == []


def test_a_sign_in_under_way_stops_when_microsoft_is_turned_off(linking, anon_client):
    asked = linking.start(anon_client)
    sql("UPDATE core_integrations SET enabled = FALSE WHERE provider = 'o365_sso'")
    refused(anon_client, linking.finish(anon_client, asked, email="pat@example.com"), 400, "not enabled")
    assert linking.forms == []


@pytest.mark.parametrize("claims", [
    {"aud": "another-app"}, {"nonce": "stale"}, {"tid": CLIENT}, {"iss": "https://evil.example/"}, {"exp": 1},
])
def test_a_token_meant_for_something_else_is_refused(linking, anon_client, claims):
    user = make_user(email_verified=True)
    refused(anon_client, linking.sign_in(anon_client, email=user["email"], **claims), 401, "verification failed")


def test_a_token_from_something_that_is_not_an_organization_is_refused(admin_client, microsoft, anon_client):
    """Any organization may sign in here, so there is no particular one to compare it with."""
    turn_on(admin_client, tenant_id="common", auto_provision=True)
    res = microsoft.sign_in(anon_client, email="pat@example.com", tid="oakridge", iss="https://login.microsoftonline.com/oakridge/v2.0")
    refused(anon_client, res, 401, "verification failed")


@pytest.mark.parametrize("claims", [{}, {"email": "pat"}, {"email": "pat@example.com", "oid": ""}])
def test_a_token_without_an_email_and_subject_is_refused(linking, anon_client, claims):
    refused(anon_client, linking.sign_in(anon_client, **claims), 401, "missing email, subject, or tenant")


def test_an_email_outside_the_listed_domains_is_refused(linking, anon_client):
    user = make_user(email="pat@oakridge.example", email_verified=True)
    refused(anon_client, linking.sign_in(anon_client, email=user["email"]), 403, "not permitted")


def test_any_organization_accounts_are_never_made_without_listed_domains(admin_client, microsoft, anon_client):
    turn_on(admin_client, tenant_id="common", auto_provision=True)
    # The settings screen will not save this, so write it directly.
    sql("""UPDATE core_integrations SET config = config || '{"allowed_domains": ""}' WHERE provider = 'o365_sso'""")
    refused(anon_client, microsoft.sign_in(anon_client, email="pat@example.com"), 403, "Allowed email domains")


def test_a_disabled_account_stays_shut_even_when_linked(linking, anon_client):
    make_user("admin_staff", is_active=False, sso_subject=f"{TENANT}:oid-1")
    refused(anon_client, linking.sign_in(anon_client, email="pat@example.com"), 403, "Account is disabled")


def test_an_account_is_not_made_when_no_username_is_free(creating, anon_client, monkeypatch):
    from app.sign_in import sso

    monkeypatch.setattr(sso, "is_reserved_username", lambda _name: True)
    refused(anon_client, creating.sign_in(anon_client, email="pat@example.com"), 409, "unique username")
    assert sql("SELECT count(*) FROM users WHERE LOWER(email) = %s", "pat@example.com")[0] == 0


def test_turning_microsoft_sign_in_on_needs_a_client_id(admin_client):
    res = admin_client.put("/api/integrations/o365", json={"enabled": True, "tenant_id": TENANT, "client_id": " ", "client_secret": "s"})
    assert res.status_code == 400 and "Client ID" in res.json()["detail"]


def test_a_linked_account_of_any_organization_still_needs_a_verified_email(admin_client, microsoft, anon_client):
    make_user("admin_staff", sso_subject=f"{TENANT}:oid-1")
    turn_on(admin_client, tenant_id="common")
    refused(anon_client, microsoft.sign_in(anon_client, email="pat@example.com", xms_edov=False), 403, "Verified email claim")


def test_after_ten_taken_usernames_a_random_one_is_made(creating, anon_client):
    for name in ["pat", *(f"pat_{n}" for n in range(1, 10))]:
        make_user(username=name)
    creating.sign_in(anon_client, email="pat@example.com")
    assert re.fullmatch(r"pat_[0-9a-f]{8}", signed_in_as(anon_client))


@pytest.mark.parametrize(("password_just_typed", "answer"), [(True, 200), (False, 403)])
def test_a_microsoft_sign_in_counts_as_confirmation_only_if_the_password_was_just_typed(
    linking, anon_client, password_just_typed, answer
):
    user = make_user("admin", email_verified=True)
    claims = {"auth_time": int(time.time())} if password_just_typed else {}
    linking.sign_in(anon_client, email=user["email"], **claims)
    assert signed_in_as(anon_client) == user["username"]
    assert anon_client.put("/api/backup/policy", json={}).status_code == answer


def test_signing_in_with_microsoft_is_noted_on_that_account_only(linking, anon_client):
    other, user = make_user("admin_staff"), make_user("admin_staff", email_verified=True)
    linking.sign_in(anon_client, email=user["email"])
    assert user_field(user["id"], "last_login_at") is not None
    assert user_field(other["id"], "last_login_at") is None


# ------------------------------------------------------------- the saved settings
def test_another_integrations_settings_are_not_read_as_microsofts(admin_client):
    sql("INSERT INTO core_integrations (provider, enabled, project_id) VALUES ('elsewhere', TRUE, 'other-project')")
    sql("UPDATE core_integrations SET enabled = TRUE")
    saved = ok(admin_client.get("/api/integrations/o365"))
    assert (saved["enabled"], saved["tenant_id"]) == (False, "")


def test_a_setting_that_is_not_sent_keeps_its_saved_value(admin_client):
    turn_on(admin_client, auto_provision=True)
    ok(admin_client.put("/api/integrations/o365", json={"allowed_domains": "other.example"}))
    saved = ok(admin_client.get("/api/integrations/o365"))
    assert (saved["enabled"], saved["tenant_id"], saved["client_id"], saved["auto_provision"], saved["allowed_domains"]) == (
        True, TENANT, CLIENT, True, "other.example")


def test_turning_microsoft_sign_in_on_needs_a_client_secret(admin_client):
    res = admin_client.put("/api/integrations/o365", json={"enabled": True, "tenant_id": TENANT, "client_id": CLIENT})
    assert res.status_code == 400 and "Client Secret" in res.json()["detail"]


@pytest.mark.parametrize(("wanted", "lands_on"), [
    ("/app/a\x01b", "/app"), ("/app/a\x7fb", "/app"), ("/app/documents?q=a b", "/app/documents?q=a b"),
])
def test_a_return_address_may_hold_spaces_but_no_control_characters(wanted, lands_on):
    from app.sign_in.sso import _sanitize_next_url

    assert _sanitize_next_url(wanted) == lands_on


# ------------------------------------------------------------- what linking an account changes
def test_linking_a_residents_account_leaves_other_residents_passwords_alone(linking, anon_client):
    other, user = make_user(), make_user(email_verified=True)
    linking.sign_in(anon_client, email=user["email"])
    assert signed_in_as(anon_client) == user["username"]
    assert user_field(other["id"], "password_hash") == other["password_hash"]


def test_linking_a_staff_account_keeps_its_password(linking, anon_client):
    user = make_user("admin_staff", email_verified=True)
    linking.sign_in(anon_client, email=user["email"])
    assert signed_in_as(anon_client) == user["username"]
    assert user_field(user["id"], "password_hash") == user["password_hash"]


@pytest.mark.parametrize("temporary", [True, False])
def test_signing_in_with_microsoft_ends_a_temporary_password_and_no_other(linking, anon_client, temporary):
    user = make_user("admin_staff", email_verified=True, is_default_password=temporary)
    earlier = sign_in(user["username"])
    linking.sign_in(anon_client, email=user["email"])
    assert signed_in_as(anon_client) == user["username"]
    assert ok(anon_client.get("/api/me"))["must_change_password"] is False
    assert user_field(user["id"], "is_default_password") is False
    assert (user_field(user["id"], "password_hash") != user["password_hash"]) is temporary
    assert signed_in_as(earlier) == (None if temporary else user["username"])


def test_the_built_in_accounts_first_password_survives_a_microsoft_sign_in(linking, anon_client):
    before = sql("UPDATE users SET email = 'boss@example.com', is_default_password = TRUE WHERE username = 'admin' "
                 "RETURNING password_hash")[0]
    linking.sign_in(anon_client, email="boss@example.com")
    assert signed_in_as(anon_client) == "admin"
    assert sql("SELECT password_hash FROM users WHERE username = 'admin'")[0] == before


def test_confirming_in_another_tab_ends_on_a_page_that_says_to_go_back(anon_client):
    from app.sign_in.sso import _sanitize_next_url

    url = "/api/auth/o365/confirmed"
    assert _sanitize_next_url(url) == url
    page = anon_client.get(url)
    assert page.status_code == 200 and "select Continue" in page.text


def test_multi_tenant_auto_provision_refuses_unverified_email():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.sign_in.sso import _provision_o365_user

    who = SimpleNamespace(
        allowed_domains=["example.com"],
        is_multi_tenant_cfg=True,
        has_verified_email=False,
    )
    with pytest.raises(HTTPException) as exc:
        _provision_o365_user(None, {"auto_provision": True}, who)
    assert exc.value.status_code == 403
