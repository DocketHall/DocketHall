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


"""A resident's phone number, preferred way to be contacted and saved addresses, and who can see them."""

import json

import psycopg
import pytest

from tests.support.accounts import make_user, sign_in
from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import make_bill, ok, sql
from tests.support.permits import limit_rates
from tests.support.platform import another_city, browser, sign_up

PROFILE = "/api/my-account/profile"
SUMMARY = "/api/my-account/summary"
VERIFY = "/api/my-account/verify-email/request"
ADDRESSES = "/api/my-account/addresses"
HOME = {"label": "Home", "line1": "12 Oak St", "city": "Oakridge", "state": "MN", "zip_code": "55000", "connection": "owner"}
CABIN = {**HOME, "label": "Lake cabin", "line1": "4 Shore Rd", "city": "Elsewhere", "state": "WI", "zip_code": "54000-1234"}


@pytest.fixture()
def resident(api_client):
    user = make_user()
    client = sign_in(user["username"])
    client.user = user
    return client


@pytest.fixture()
def neighbor(api_client):
    return sign_in(make_user()["username"])


def add(client, address=HOME, **changes) -> list[dict]:
    return ok(client.post(ADDRESSES, json={**address, **changes}), 201)["addresses"]


def saved(client) -> list[dict]:
    mine = ok(client.get("/api/me"))["addresses"]
    assert ok(client.get("/api/my-account/summary"))["user"]["addresses"] == mine
    return mine


def blamed(res) -> list[str]:
    assert res.status_code in (400, 422), res.text
    return [error["loc"][-1] for error in res.json()["detail"]]


def test_a_resident_adds_changes_and_deletes_addresses(resident):
    assert saved(resident) == []
    [home] = add(resident)
    assert home == {**HOME, "id": home["id"], "line2": "", "is_mailing": False, "verification": home["verification"]}
    assert [a["label"] for a in add(resident, CABIN)] == ["Home", "Lake cabin"]

    changed = ok(resident.put(f"{ADDRESSES}/{home['id']}", json={**HOME, "line2": " Unit 2 ", "state": "mn", "connection": "renter"}))
    assert changed["addresses"][0] == {**home, "line2": "Unit 2", "connection": "renter"}, "It keeps its id"
    assert saved(resident) == changed["addresses"]

    left = ok(resident.delete(f"{ADDRESSES}/{home['id']}"))["addresses"]
    assert [a["label"] for a in left] == ["Lake cabin"]
    assert saved(resident) == left


def test_only_one_address_is_the_mailing_address(resident):
    home = add(resident, is_mailing=True)[0]
    assert [a["is_mailing"] for a in add(resident, CABIN, is_mailing=True)] == [False, True]
    ok(resident.put(f"{ADDRESSES}/{home['id']}", json={**HOME, "is_mailing": True}))
    assert [a["is_mailing"] for a in saved(resident)] == [True, False]
    with pytest.raises(psycopg.errors.UniqueViolation):
        sql("UPDATE user_addresses SET is_mailing = TRUE WHERE user_id = %s", resident.user["id"])


def test_there_is_a_limit_to_the_addresses_of_one_person(resident, neighbor):
    for number in range(10):
        add(resident, label=f"Rental {number}")
    res = resident.post(ADDRESSES, json=HOME)
    assert res.status_code == 409 and "up to 10" in res.json()["detail"]
    add(neighbor)
    ok(resident.delete(f"{ADDRESSES}/{saved(resident)[0]['id']}"))
    add(resident)


@pytest.mark.parametrize(("field", "value"), [
    ("label", " "), ("line1", ""), ("city", ""), ("state", "ZZ"), ("state", ""), ("zip_code", "5500"),
    ("zip_code", "55000-"), ("connection", "neighbor"), ("label", "x" * 61), ("line2", "x" * 61),
])
def test_an_address_with_a_mistake_is_refused_and_the_field_named(resident, field, value):
    assert blamed(resident.post(ADDRESSES, json={**HOME, field: value})) == [field]
    [home] = add(resident)
    assert blamed(resident.put(f"{ADDRESSES}/{home['id']}", json={**HOME, field: value})) == [field]
    assert saved(resident) == [home]


def test_nobody_else_can_change_or_delete_an_address(resident, neighbor, admin_client):
    [home] = add(resident, is_mailing=True)
    [theirs] = add(neighbor, CABIN, is_mailing=True)
    for other in (neighbor, admin_client):
        assert other.put(f"{ADDRESSES}/{home['id']}", json={**CABIN, "is_mailing": True}).status_code == 404
        assert other.delete(f"{ADDRESSES}/{home['id']}").status_code == 404
    assert saved(resident) == [home]
    assert saved(neighbor) == [theirs], "A refused change must not touch the caller's own mailing address"


def test_a_verified_email_address_is_not_sent_another_link(api_client):
    res = ok(sign_up().post("/api/my-account/verify-email/request"))
    assert (res["already_verified"], res["message"]) == (True, "Your email address is already verified.")


def test_signing_in_is_needed(anon_client):
    assert anon_client.post(ADDRESSES, json=HOME).status_code == 401
    assert anon_client.put(f"{ADDRESSES}/1", json=HOME).status_code == 401
    assert anon_client.delete(f"{ADDRESSES}/1").status_code == 401


def test_the_details_are_sent_to_nobody_else(resident, neighbor, admin_client):
    ok(resident.put(PROFILE, json={"phone": "651-555-0142", "preferred_contact": "text"}))
    add(resident)
    user_id = resident.user["id"]
    listed = next(u for u in ok(admin_client.get("/api/users")) if u["id"] == user_id)
    edited = ok(admin_client.patch(f"/api/users/{user_id}", json={"title": "Resident"}))
    for user in (listed, edited):
        assert not {"phone", "preferred_contact", "addresses"} & user.keys()
    seen = [
        admin_client.get("/api/users"), admin_client.get("/api/audit"),
        *(client.get(path) for client in (neighbor, admin_client) for path in ("/api/me", "/api/my-account/summary")),
    ]
    for res in seen:
        assert res.status_code == 200
        assert "12 Oak St" not in res.text and "651-555-0142" not in res.text


def test_a_saved_address_does_not_open_the_bills_for_it(resident, admin_client):
    make_bill(admin_client, service_address="12 Oak St", payer_name="Somebody Else", payer_email="else@example.com")
    before = ok(resident.get("/api/my-account/summary"))
    add(resident)
    after = ok(resident.get("/api/my-account/summary"))
    assert after["bills"] == before["bills"] == []
    assert after["counts"] == before["counts"]


def test_phone_and_preferred_contact_are_saved(resident):
    assert ok(resident.get("/api/me"))["phone"] == ""
    sent = {"phone": " 651-555-0142 x3 ", "preferred_contact": "phone"}
    changed = ok(resident.put(PROFILE, json=sent))
    assert (changed["phone"], changed["preferred_contact"]) == ("651-555-0142 x3", "phone")
    me = ok(resident.get("/api/me"))
    assert (me["phone"], me["preferred_contact"]) == ("651-555-0142 x3", "phone")
    ok(resident.put(PROFILE, json={"first_name": "Pat"}))
    assert ok(resident.get("/api/me"))["phone"] == "651-555-0142 x3"


def test_a_phone_number_that_cannot_be_called_is_refused(resident):
    assert blamed(resident.put(PROFILE, json={"phone": "call me"})) == ["phone"]
    assert blamed(resident.put(PROFILE, json={"preferred_contact": "fax"})) == ["preferred_contact"]


def test_a_call_or_text_needs_a_number(resident):
    assert blamed(resident.put(PROFILE, json={"preferred_contact": "text"})) == ["phone"]
    ok(resident.put(PROFILE, json={"phone": "651-555-0142", "preferred_contact": "text"}))
    assert blamed(resident.put(PROFILE, json={"phone": ""})) == ["phone"]
    ok(resident.put(PROFILE, json={"phone": "", "preferred_contact": "email"}))


def test_signing_up_asks_for_a_name(anon_client):
    body = {"email": "pat@example.com", "password": "Correct-Horse-Battery-9"}
    assert blamed(anon_client.post("/api/register", json=body)) == ["first_name"]
    assert blamed(anon_client.post("/api/register", json={**body, "first_name": "  "})) == ["first_name"]
    ok(anon_client.post("/api/register", json={**body, "first_name": " Pat ", "last_name": " Lee "}), 201)
    me = ok(anon_client.get("/api/me"))
    assert (me["first_name"], me["last_name"]) == ("Pat", "Lee")


def test_somebody_with_one_name_can_sign_up(anon_client):
    body = {"email": "pat@example.com", "password": "Correct-Horse-Battery-9", "first_name": "Pat"}
    ok(anon_client.post("/api/register", json=body), 201)
    assert ok(anon_client.get("/api/me"))["last_name"] == ""


def test_an_account_without_a_name_keeps_working(resident):
    me = ok(resident.get("/api/me"))
    assert (me["first_name"], me["last_name"], me["phone"], me["addresses"]) == ("", "", "", [])
    ok(resident.put(PROFILE, json={"phone": "651-555-0142"}))
    add(resident)


def test_deleting_an_account_deletes_its_addresses_and_switching_it_off_keeps_them(resident, neighbor, admin_client):
    add(resident)
    add(neighbor)
    user = f"/api/users/{resident.user['id']}"
    count = "SELECT count(*) FROM user_addresses WHERE user_id = %s"
    ok(admin_client.patch(user, json={"is_active": False}))
    assert resident.get("/api/me").status_code == 401
    assert sql(count, resident.user["id"])[0] == 1
    ok(admin_client.patch(user, json={"is_active": True}))
    assert len(saved(sign_in(resident.user["username"]))) == 1
    ok(admin_client.delete(user))
    assert sql(count, resident.user["id"])[0] == 0
    assert len(saved(neighbor)) == 1


def test_cities_that_share_a_server_keep_their_addresses_apart(resident, monkeypatch):
    from app import tenancy

    [home] = add(resident)
    with another_city(monkeypatch) as (slug, schema):
        resident.headers["X-Tenant-Slug"] = "default"
        there = browser(**{"X-Tenant-Slug": slug})
        body = {"email": resident.user["email"], "password": "Correct-Horse-Battery-9", "first_name": "Pat"}
        ok(there.post("/api/register", json=body), 201)
        assert saved(there) == []
        assert there.put(f"{ADDRESSES}/{home['id']}", json=CABIN).status_code == 404
        [cabin] = add(there, CABIN)
        with tenancy.tenant_context(slug, schema):
            from app.db import pool

            with pool.connection() as conn:
                assert conn.execute("SELECT label FROM user_addresses").fetchall()[0][0] == "Lake cabin"
        assert cabin["label"] == "Lake cabin"
    assert saved(resident) == [home]


def test_a_full_backup_brings_the_details_back(resident, admin_client):
    ok(resident.put(PROFILE, json={"phone": "651-555-0142", "preferred_contact": "text"}))
    add(resident, is_mailing=True)
    before = saved(resident)
    archive = download_archive(admin_client)
    ok(resident.delete(f"{ADDRESSES}/{before[0]['id']}"))
    assert restore(admin_client, archive).status_code == 200
    back = sign_in(resident.user["username"])
    assert saved(back) == before, "The ids are the same"
    assert ok(back.get("/api/me"))["phone"] == "651-555-0142"
    assert len(add(back, CABIN)) == 2


def test_a_backup_without_accounts_has_no_addresses_and_leaves_them_alone(resident, admin_client):
    add(resident)
    archive = download_archive(admin_client, include_users=False)
    with pytest.raises(KeyError):
        rows(archive, "user_addresses")
    add(resident, CABIN)
    assert restore(admin_client, archive).status_code == 200
    assert [a["label"] for a in saved(resident)] == ["Home", "Lake cabin"]


def test_a_backup_from_before_there_were_addresses_can_be_restored(resident, admin_client):
    import io
    import zipfile

    add(resident)
    full = download_archive(admin_client)
    users = [{k: v for k, v in u.items() if k not in ("phone", "preferred_contact")} for u in rows(full, "users")]
    old = rebuild(full, tables={"users": users}, manifest=lambda m: m["table_checksums"].pop("data/user_addresses.json"))
    with zipfile.ZipFile(io.BytesIO(old)) as before:
        parts = {n: before.read(n) for n in before.namelist() if n != "data/user_addresses.json"}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as after:
        for name, data in parts.items():
            after.writestr(name, data)
    assert "user_addresses" not in json.loads(parts["manifest.json"])["table_checksums"]
    assert restore(admin_client, out.getvalue()).status_code == 200
    me = ok(sign_in(resident.user["username"]).get("/api/me"))
    assert (me["phone"], me["preferred_contact"], me["addresses"]) == ("", "", [])


def test_two_addresses_saved_at_once_leave_one_mailing_address(resident):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(4) as threads:
        answers = list(threads.map(lambda n: resident.post(ADDRESSES, json={**HOME, "label": f"No. {n}", "is_mailing": True}), range(4)))
    assert [res.status_code for res in answers] == [201] * 4
    assert sum(a["is_mailing"] for a in saved(resident)) == 1


def test_saving_a_profile_with_your_own_email_address_is_not_refused(api_client):
    client = sign_in(make_user(email="pat.lee@example.com")["username"])
    ok(client.put(PROFILE, json={"email": "pat.lee@example.com", "first_name": "Sam"}))


def test_the_hosts_support_account_has_no_profile_to_change(api_client, support_account):
    support = browser()
    ok(support.post("/api/login", json=support_account))
    for refused in (support.put(PROFILE, json={"first_name": "Sam"}), support.post(ADDRESSES, json=HOME)):
        assert (refused.status_code, refused.json()["detail"]) == (400, "Platform support sessions do not have a local profile")
    refused = support.post(VERIFY)
    assert (refused.status_code, refused.json()["detail"]) == (400, "Platform support sessions do not have a local profile email")


def test_a_profile_change_with_nothing_in_it_is_refused(resident):
    assert resident.put(PROFILE, json={}).status_code == 400


def test_only_a_new_email_address_has_to_be_verified_again(api_client):
    make_user(email="taken@example.com")
    client = sign_in(make_user(email="pat.lee@example.com", email_verified=True)["username"])

    def change(**fields):
        now = ok(client.put(PROFILE, json=fields))
        return now["email"], now["email_verified"]

    assert change(first_name="Sam") == ("pat.lee@example.com", True)
    assert change(email="Pat.Lee@example.com")[1] is True
    assert client.put(PROFILE, json={"email": "taken@example.com"}).status_code == 409
    assert change(email="sam.lee@example.com") == ("sam.lee@example.com", False)


def test_there_is_nothing_to_verify_without_an_email_address(api_client):
    refused = sign_in(make_user(email="")["username"]).post(VERIFY)
    assert (refused.status_code, refused.json()["detail"]) == (400, "Save an email address on your profile before requesting verification")


def test_no_verification_link_is_made_without_the_sites_address(resident, monkeypatch):
    monkeypatch.setattr("app.my_account.get_app_base_url", lambda *_, **__: "")
    refused = resident.post(VERIFY)
    assert refused.status_code == 400 and "APP_BASE_URL" in refused.json()["detail"]


def test_only_three_verification_emails_an_hour(resident, monkeypatch):
    limit_rates(monkeypatch)
    assert [resident.post(VERIFY).status_code for _ in range(4)] == [200, 200, 200, 429]


@pytest.fixture()
def proven(api_client):
    user = make_user(email="pat.lee@example.com", email_verified=True)
    return sign_in(user["username"])


def subscribe(topic, email="pat.lee@example.com", active=True):
    sql("INSERT INTO public_subscriptions (email, topic, token, is_active) VALUES (%s, %s, %s, %s)",
        email, topic, f"{topic}-{email}", active)


def test_the_account_page_lists_only_your_own_active_subscriptions(proven):
    subscribe("news")
    subscribe("agendas", active=False)
    subscribe("alerts", email="someone.else@example.com")
    summary = ok(proven.get(SUMMARY))
    assert [s["topic"] for s in summary["subscriptions"]] == ["news"]
    assert summary["unavailable"] == []


def test_the_account_page_gives_as_many_as_asked_for_and_says_if_there_are_more(proven):
    for topic in ("agendas", "alerts", "news"):
        subscribe(topic)
    page = proven.get(SUMMARY, params={"limit": 2})
    assert (len(ok(page)["subscriptions"]), page.headers["x-has-more"]) == (2, "true")


def test_a_bill_with_nothing_left_to_pay_is_not_counted_as_unpaid(proven, admin_client):
    make_bill(admin_client, payer_email="pat.lee@example.com")
    assert ok(proven.get(SUMMARY))["counts"]["unpaid_items"] == 1
    sql("UPDATE municipal_bills SET amount_paid_cents = amount_due_cents, payment_status = 'partial'")
    assert ok(proven.get(SUMMARY))["counts"]["unpaid_items"] == 0


def test_another_services_key_does_not_turn_on_card_payments(resident):
    from app.crypto import encrypt_secret

    sql("DELETE FROM core_integrations")
    sql("INSERT INTO core_integrations (provider, enabled, api_key) VALUES ('openai', TRUE, %s)", encrypt_secret("sk-test"))
    assert ok(resident.get(SUMMARY))["stripe_enabled"] is False
