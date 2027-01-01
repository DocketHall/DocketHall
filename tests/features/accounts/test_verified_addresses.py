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

"""Asking the city to verify an address, how staff decide, and whom the city then counts as a resident."""

import json
from datetime import date, timedelta

import pytest

from app import storage
from tests.support.accounts import browser, make_user, sign_in
from tests.support.backup import download_archive, restore
from tests.support.payments import ok, sql
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree

ADDRESSES = "/api/my-account/addresses"
RESIDENCY = "/api/residency"
HOME = {"label": "Home", "line1": "12 Oak Street", "city": "Oakridge", "state": "MN", "zip_code": "55000", "connection": "owner"}
RULES = {"enabled": True, "connections": ["owner", "renter"], "must_live_there": True, "owner_years": 3, "renter_years": 1}
PDF = ("bill.pdf", small_pdf("a water bill"), "application/pdf")


@pytest.fixture()
def rules(admin_client):
    def save(**changes):
        return ok(admin_client.put(f"{RESIDENCY}/settings", json={**RULES, **changes}))

    save()
    return save


@pytest.fixture()
def clerk(api_client, rules):
    return sign_in(make_user("non_admin_staff", permissions=json.dumps(["residents.verify"]))["username"])


def person(**fields):
    user = make_user(**{"first_name": "Pat", "last_name": "Lee", **fields})
    client = sign_in(user["username"])
    client.user = user
    return client


@pytest.fixture()
def resident(api_client, rules):
    return person()


def add(client, **changes) -> int:
    return ok(client.post(ADDRESSES, json={**HOME, **changes}), 201)["addresses"][-1]["id"]


def send(client, address_id, file=PDF, **data):
    sent = {"proof_kind": "utility_bill", "lives_there": "true", **data}
    return client.post(f"{ADDRESSES}/{address_id}/verification", data=sent, files={"file": file} if file else None)


def ask(client, address_id, **data) -> dict:
    return ok(send(client, address_id, **data), 201)["addresses"][-1]["verification"]


def standing(client, address_id) -> dict:
    return next(a for a in ok(client.get("/api/me"))["addresses"] if a["id"] == address_id)["verification"]


def waiting(clerk) -> list[dict]:
    return ok(clerk.get(f"{RESIDENCY}/requests"))["requests"]


def approve(clerk, kind="utility_bill") -> dict:
    [request] = waiting(clerk)
    ok(agree(clerk, "POST", f"{RESIDENCY}/requests/{request['id']}/approve", json={"proof_kind": kind}))
    return request


def test_approving_asks_only_when_a_file_is_deleted_by_it(resident, clerk):
    home = add(resident)
    ask(resident, home)
    [request] = waiting(clerk)
    url = f"{RESIDENCY}/requests/{request['id']}/approve"
    asked = clerk.post(url, json={"proof_kind": "utility_bill"})
    assert asked.status_code == 409 and "proof is deleted" in asked.json()["detail"] and proof_key(resident)
    ok(agree(clerk, "POST", url, json={"proof_kind": "utility_bill"}))
    ask(resident, add(resident), file=None, in_person="true", proof_kind="photo_id")
    [request] = waiting(clerk)
    ok(clerk.post(f"{RESIDENCY}/requests/{request['id']}/approve", json={"proof_kind": "photo_id"}))


def proof_key(client) -> str:
    return sql("SELECT proof_file_key FROM address_verifications WHERE user_id = %s ORDER BY id DESC", client.user["id"])[0]


def is_stored(key) -> bool:
    try:
        storage.get_storage_client().get_object(storage.document_bucket(), key).close()
    except Exception:
        return False
    return True


def blamed(res) -> list[str]:
    assert res.status_code in (400, 413, 422), res.text
    return [error["loc"][-1] for error in res.json()["detail"]]


def test_staff_approve_an_address_from_its_proof(resident, clerk):
    home = add(resident)
    assert standing(resident, home)["state"] == "none"
    assert ask(resident, home)["waiting"] is True
    [request] = waiting(clerk)
    assert (request["name"], request["address"], request["has_file"]) == ("Pat Lee", "12 Oak Street, Oakridge, MN 55000", True)
    proof = clerk.get(f"{RESIDENCY}/requests/{request['id']}/proof")
    assert proof.content == PDF[1] and proof.headers["content-disposition"].startswith("attachment")

    key = proof_key(resident)
    assert is_stored(key)
    approve(clerk, "photo_id")
    now = standing(resident, home)
    assert (now["state"], now["waiting"], now["is_resident"]) == ("verified", False, True)
    assert waiting(clerk) == []
    assert not is_stored(key) and proof_key(resident) == "", "The proof is not kept"
    assert clerk.get(f"{RESIDENCY}/requests/{request['id']}/proof").status_code == 404
    [kept] = ok(clerk.get(f"{RESIDENCY}/verified"))["people"]
    for words, people in (("oak lee", 1), ("LEE  pat", 1), ("oak elm", 0)):
        assert len(ok(clerk.get(f"{RESIDENCY}/verified", params={"search": words}))["people"]) == people
    assert kept["proof_kind"] == "photo_id" and kept["decided_by"] and kept["decided_on"], "What staff saw, who and when are kept"
    assert now["until"] == kept["expires_on"] != "", "The resident sees how long it lasts"


def test_staff_see_the_citys_day_not_the_utc_day(resident, clerk):
    sql("UPDATE site_settings SET city_timezone = 'America/Chicago' WHERE id = 1")
    try:
        ask(resident, add(resident))
        # 9 PM on January 10 in Chicago is already January 11 in UTC.
        sql("UPDATE address_verifications SET requested_at = '2030-01-11 03:00+00' WHERE user_id = %s", resident.user["id"])
        [request] = waiting(clerk)
        assert request["requested_on"] == "2030-01-10"
        approve(clerk)
        sql("UPDATE address_verifications SET decided_at = '2030-01-12 03:00+00' WHERE user_id = %s", resident.user["id"])
        [kept] = ok(clerk.get(f"{RESIDENCY}/verified"))["people"]
        assert (kept["requested_on"], kept["decided_on"]) == ("2030-01-10", "2030-01-11")
    finally:
        sql("UPDATE site_settings SET city_timezone = '' WHERE id = 1")


def test_a_declined_request_says_why_and_can_be_sent_again(resident, clerk):
    home = add(resident)
    ask(resident, home)
    key = proof_key(resident)
    url = f"{RESIDENCY}/requests/{waiting(clerk)[0]['id']}/decline"
    assert blamed(clerk.post(url, json={"reason": "  "})) == ["reason"]
    ok(clerk.post(url, json={"reason": "The bill is from 2019"}))
    now = standing(resident, home)
    assert (now["state"], now["reason"], now["is_resident"]) == ("declined", "The bill is from 2019", False)
    assert not is_stored(key)
    assert clerk.post(url, json={"reason": "Again"}).status_code == 409
    assert ask(resident, home)["waiting"] is True


def test_an_approval_leaves_an_earlier_refusal_on_record(resident, clerk):
    home = add(resident)
    ask(resident, home)
    ok(agree(clerk, "POST", f"{RESIDENCY}/requests/{waiting(clerk)[0]['id']}/decline", json={"reason": "The bill is from 2019"}))
    ask(resident, home)
    approve(clerk)
    assert sql("SELECT array_agg(status ORDER BY id) FROM address_verifications") == (["declined", "approved"],)


def test_proof_can_be_shown_at_city_hall(resident, clerk):
    home = add(resident)
    assert blamed(send(resident, home, file=None)) == ["file"]
    ask(resident, home, file=None, in_person="true", proof_kind="photo_id")
    assert approve(clerk)["has_file"] is False
    assert standing(resident, home)["is_resident"]


@pytest.mark.parametrize(("file", "says"), [
    (("bill.exe", b"MZ", "application/pdf"), "Send a PDF, JPG, PNG, WEBP or HEIC file"),
    (("bill.pdf", b"not a pdf", "application/pdf"), "not a valid PDF"),
    (("bill.pdf", b"%PDF-1.4\n%%EOF", "application/pdf"), "PDF is damaged"),
])
def test_only_a_document_or_a_photo_is_taken(resident, file, says):
    res = send(resident, add(resident), file=file)
    assert blamed(res) == ["file"] and says in res.json()["detail"][0]["msg"]


def test_a_file_that_is_too_large_is_refused(resident):
    assert blamed(send(resident, add(resident), file=("bill.pdf", b"%PDF-" + b"0" * (8 * 1024 * 1024), "application/pdf"))) == ["file"]


@pytest.mark.parametrize("change", [{"line1": "99 Elm Street"}, {"line2": "Unit 2"}, {"zip_code": "55001"}, {"connection": "renter"}])
def test_changing_where_the_address_is_ends_the_approval(resident, clerk, change):
    home = add(resident)
    ask(resident, home)
    approve(clerk)
    ok(resident.put(f"{ADDRESSES}/{home}", json={**HOME, **change}))
    assert standing(resident, home)["state"] == "none"
    assert ok(clerk.get(f"{RESIDENCY}/verified"))["people"] == []


def test_renaming_an_address_keeps_the_approval(resident, clerk):
    home = add(resident)
    ask(resident, home)
    approve(clerk)
    ok(resident.put(f"{ADDRESSES}/{home}", json={**HOME, "label": "My house", "is_mailing": True}))
    assert standing(resident, home)["is_resident"]


@pytest.mark.parametrize("leave", ["withdraw", "change", "delete", "delete the account"])
def test_the_proof_is_deleted_when_the_request_goes(resident, clerk, admin_client, leave):
    home = add(resident)
    ask(resident, home)
    key = proof_key(resident)
    if leave == "withdraw":
        ok(resident.delete(f"{ADDRESSES}/{home}/verification"))
        assert resident.delete(f"{ADDRESSES}/{home}/verification").status_code == 409
    elif leave == "change":
        ok(resident.put(f"{ADDRESSES}/{home}", json={**HOME, "line1": "99 Elm Street"}))
    elif leave == "delete":
        ok(resident.delete(f"{ADDRESSES}/{home}"))
    else:
        ok(admin_client.delete(f"/api/users/{resident.user['id']}"))
    assert waiting(clerk) == []
    assert not is_stored(key)


@pytest.mark.parametrize(("connection", "years"), [("owner", 3), ("renter", 1)])
def test_an_approval_expires_and_can_be_renewed_before_that(resident, clerk, connection, years):
    home = add(resident, connection=connection)
    ask(resident, home)
    approve(clerk)
    left = sql("SELECT expires_on - requested_at::date FROM address_verifications WHERE user_id = %s", resident.user["id"])[0]
    assert 365 * years - 2 <= left <= 365 * years + 2

    renewal = ask(resident, home)
    assert (renewal["state"], renewal["waiting"], renewal["is_resident"]) == ("verified", True, True), "It counts while the city looks"
    approve(clerk)
    assert len(ok(clerk.get(f"{RESIDENCY}/verified"))["people"]) == 1
    sql("UPDATE address_verifications SET expires_on = current_date - 2 WHERE user_id = %s", resident.user["id"])
    now = standing(resident, home)
    assert (now["state"], now["is_resident"]) == ("expired", False)
    assert ok(clerk.get(f"{RESIDENCY}/verified"))["people"] == []


def test_staff_can_end_an_approval(resident, clerk):
    home = add(resident)
    ask(resident, home)
    approved = approve(clerk)
    ok(clerk.post(f"{RESIDENCY}/verified/{approved['id']}/end", json={"reason": "Moved away"}))
    now = standing(resident, home)
    assert (now["state"], now["reason"], now["is_resident"]) == ("ended", "Moved away", False)


def test_the_city_sets_who_can_ask_and_who_counts(resident, clerk, rules):
    home, shop = add(resident), add(resident, label="Shop", connection="business")
    assert send(resident, shop).status_code == 409
    assert blamed(send(resident, home, lives_there="false")) == ["lives_there"]
    ask(resident, home)
    rows = {a["id"]: a for a in ok(resident.get("/api/me"))["addresses"]}
    assert rows[home]["verification"]["waiting"]
    approve(clerk)
    rules(connections=["renter"])
    now = standing(resident, home)
    assert (now["state"], now["is_resident"]) == ("verified", False), "The rules of today decide"
    rules(must_live_there=False, connections=["owner", "business"])
    ok(send(resident, shop, lives_there="false"), 201)


def test_nobody_can_ask_until_the_city_turns_it_on(resident, rules):
    home = add(resident)
    rules(enabled=False)
    assert ok(resident.get("/api/my-account/summary"))["address_checks"]["enabled"] is False
    assert send(resident, home).status_code == 409


def test_an_address_has_one_request_at_a_time_and_only_from_its_owner(resident, clerk):
    home = add(resident)
    assert send(person(), home).status_code == 404
    ask(resident, home)
    key = proof_key(resident)
    assert send(resident, home).status_code == 409
    assert is_stored(key) and len(waiting(clerk)) == 1


def test_the_hosts_support_account_has_no_address_to_verify(resident, support_account):
    home = add(resident)
    support = browser()
    ok(support.post("/api/login", json=support_account))
    for refused in (send(support, home), support.delete(f"{ADDRESSES}/{home}/verification")):
        assert (refused.status_code, refused.json()["detail"]) == (400, "Platform support sessions do not have a local profile")


def test_who_may_decide(resident, clerk, admin_client, anon_client):
    ask(resident, add(resident))
    request = f"{RESIDENCY}/requests/{waiting(clerk)[0]['id']}"
    other = sign_in(make_user("non_admin_staff", permissions=json.dumps(["settings.manage"]))["username"])
    for client, code in ((anon_client, 401), (resident, 403), (other, 403)):
        assert client.get(f"{RESIDENCY}/requests").status_code == code
        assert client.get(f"{request}/proof").status_code == code
        assert client.post(f"{request}/approve", json={"proof_kind": "lease"}).status_code == code
    assert clerk.put(f"{RESIDENCY}/settings", json=RULES).status_code == 403
    assert "12 Oak" not in admin_client.get("/api/audit").text, "The audit log does not say which address"


def test_staff_see_what_other_records_say_without_the_names(resident, clerk):
    sql("INSERT INTO utility_accounts (account_number, customer_name, service_address) VALUES "
        "('U-1', 'LEE, PATRICIA', '12 Oak St.'), ('U-2', 'Kim Doe', '12 Oakwood St'), ('U-3', 'Sam Roe', '112 Oak St')")
    sql("INSERT INTO permit_parcels (parcel_id, address, owner_name) VALUES ('P-1', '12 OAK STREET, Oakridge', 'Jordan Smith')")
    neighbor = person(last_name="Roe")
    ask(neighbor, add(neighbor, line1="12 Oak St"))
    approve(clerk)
    ask(resident, add(resident))
    [request] = waiting(clerk)
    assert sorted(request["hints"]) == [
        "Other people verified at this address: 1.",
        "Property record at this address, in a different last name.",
        "Utility account at this address, in a matching last name.",
    ]


def test_a_record_that_holds_only_the_last_name_matches_it(resident, clerk):
    sql("INSERT INTO utility_accounts (account_number, customer_name, service_address) VALUES ('U-1', 'Lee', '12 Oak Street')")
    ask(resident, add(resident))
    [request] = waiting(clerk)
    assert request["hints"] == ["Utility account at this address, in a matching last name."]


def test_someone_whose_approval_was_ended_no_longer_counts_at_the_address(resident, clerk):
    neighbor = person(last_name="Roe")
    ask(neighbor, add(neighbor))
    approved = approve(clerk)
    ok(clerk.post(f"{RESIDENCY}/verified/{approved['id']}/end", json={"reason": "Moved away"}))
    ask(resident, add(resident))
    assert waiting(clerk)[0]["hints"] == []


def test_someone_elses_approval_at_the_same_home_does_not_make_a_person_a_resident(resident, clerk, rules):
    rules(must_live_there=False)
    landlord_home = add(resident)
    ask(resident, landlord_home, lives_there="false")
    approve(clerk)
    tenant = person(last_name="Roe")
    tenant_home = add(tenant)
    ask(tenant, tenant_home)
    approve(clerk)
    rules()  # only those who live there count
    assert standing(tenant, tenant_home)["is_resident"]
    now = standing(resident, landlord_home)
    assert (now["state"], now["is_resident"]) == ("verified", False)


def test_one_person_can_send_only_so_many_requests_a_day(resident, monkeypatch):
    from app.accounts import residency_routes

    monkeypatch.setattr(residency_routes, "REQUESTS_PER_DAY", 1)
    ask(resident, add(resident))
    second = send(resident, add(resident, line1="99 Elm Street"))
    assert second.status_code == 429 and int(second.headers["retry-after"]) > 0


def test_the_bell_shows_requests_to_those_who_may_decide(resident, clerk, admin_client):
    ask(resident, add(resident))
    for client, count in ((clerk, 1), (admin_client, 1), (resident, 0)):
        items = [i for i in ok(client.get("/api/notifications/pending"))["items"] if i["category"] == "residency"]
        assert len(items) == count
    assert ok(clerk.post("/api/notifications/resolve", json={"item_key": items[0]["key"] if items else "residency-1"}))


@pytest.mark.parametrize(("one", "other", "same"), [
    ("12 Oak Street|Apt. 2", "12 oak st #2|", True), ("12 N. Oak Ave|", "12 North Oak Avenue|", True), ("5 O'Brien Rd|", "5 OBrien Road|", True),
    ("12 Oak St|Unit 2", "12 Oak St|Unit 3", False), ("12 Oak St|", "12 Oak Ave|", False), ("12 Oak St|", "112 Oak St|", False),
])
def test_one_home_is_known_however_it_is_written(one, other, same):
    from app.people.residency import household_key

    first, second = (household_key({"line1": t.split("|")[0], "line2": t.split("|")[1], "zip_code": z}) for t, z in ((one, "55000"), (other, "55000-1234")))
    assert (first == second) is same


def test_a_backup_brings_approvals_and_rules_back(resident, clerk, admin_client, rules):
    home = add(resident)
    ask(resident, home)
    approve(clerk)
    rules(renter_years=2)
    archive = download_archive(admin_client)
    ok(resident.delete(f"{ADDRESSES}/{home}"))
    rules(renter_years=5)
    assert restore(admin_client, archive).status_code == 200
    assert standing(sign_in(resident.user["username"]), home)["is_resident"]
    assert ok(sign_in(clerk_name(clerk)).get(f"{RESIDENCY}/settings"))["renter_years"] == 2


def clerk_name(client) -> str:
    return sql("SELECT username FROM users WHERE role = 'non_admin_staff' ORDER BY id DESC")[0]


def test_an_approval_still_counts_on_its_last_day(resident, clerk):
    from app.values.civic_time import city_today
    from app.db import pool

    home = add(resident)
    ask(resident, home)
    approve(clerk)
    with pool.connection() as conn:
        last_day = city_today(conn)
    sql("UPDATE address_verifications SET expires_on = %s WHERE user_id = %s", last_day, resident.user["id"])
    now = standing(resident, home)
    assert (now["state"], now["is_resident"]) == ("verified", True)


def test_waiting_requests_come_a_page_at_a_time(resident, clerk):
    for number in (1, 2, 3):
        ask(resident, add(resident, line1=f"{number} Oak Street"))
    first = clerk.get(f"{RESIDENCY}/requests", params={"limit": 2})
    assert (len(ok(first)["requests"]), first.headers["x-has-more"]) == (2, "true")
    rest = clerk.get(f"{RESIDENCY}/requests", params={"limit": 2, "offset": 2})
    assert (len(ok(rest)["requests"]), rest.headers["x-has-more"]) == (1, "false")


def households(client) -> list[str]:
    from app.db import pool
    from app.people.residency import resident_households

    with pool.connection() as conn:
        return resident_households(conn, client.user["id"])


def today():
    from app.values.civic_time import city_today
    from app.db import pool

    with pool.connection() as conn:
        return city_today(conn)


def test_only_an_approval_that_still_runs_makes_a_household(resident, clerk):
    ask(resident, add(resident))
    assert households(resident) == []
    approved = approve(clerk)
    assert len(households(resident)) == 1
    sql("UPDATE address_verifications SET expires_on = %s", today() - timedelta(days=1))
    assert households(resident) == []
    sql("UPDATE address_verifications SET expires_on = %s", today())
    ok(clerk.post(f"{RESIDENCY}/verified/{approved['id']}/end", json={"reason": "Moved away"}))
    assert households(resident) == []


def test_a_declined_request_after_an_expired_approval_shows_no_end_date(resident, clerk):
    home = add(resident)
    ask(resident, home)
    approve(clerk)
    sql("UPDATE address_verifications SET expires_on = %s", today() - timedelta(days=1))
    ask(resident, home)
    [request] = waiting(clerk)
    ok(agree(clerk, "POST", f"{RESIDENCY}/requests/{request['id']}/decline", json={"reason": "Old bill"}))
    now = standing(resident, home)
    assert (now["state"], now["until"]) == ("declined", "")


def test_deciding_one_request_keeps_the_proof_of_another(resident, clerk):
    neighbor = person(last_name="Roe")
    ask(resident, add(resident))
    ask(neighbor, add(neighbor, line1="4 Elm Street"))
    first = waiting(clerk)[0]
    ok(agree(clerk, "POST", f"{RESIDENCY}/requests/{first['id']}/approve", json={"proof_kind": "lease"}))
    assert is_stored(proof_key(neighbor))


def test_a_request_is_withdrawn_only_by_its_sender_and_only_for_that_address(resident, clerk):
    home, cabin = add(resident), add(resident, label="Cabin", line1="4 Shore Road")
    ask(resident, home)
    ask(resident, cabin)
    assert person().delete(f"{ADDRESSES}/{home}/verification").status_code == 409
    assert standing(resident, home)["waiting"]
    ok(resident.delete(f"{ADDRESSES}/{home}/verification"))
    assert (standing(resident, home)["waiting"], standing(resident, cabin)["waiting"]) == (False, True)


def test_deleting_an_address_leaves_other_approvals(resident, clerk):
    home = add(resident)
    ask(resident, home)
    approve(clerk)
    neighbor = person(last_name="Roe")
    elm = add(neighbor, line1="4 Elm Street")
    ask(neighbor, elm)
    approve(clerk)
    ok(resident.delete(f"{ADDRESSES}/{home}"))
    assert standing(neighbor, elm)["is_resident"]


def test_staff_search_the_verified_through_the_last_day(resident, clerk):
    ask(resident, add(resident))
    approve(clerk)
    sql("UPDATE address_verifications SET expires_on = %s", today())

    def found(search):
        return len(ok(clerk.get(f"{RESIDENCY}/verified", params={"search": search}))["people"])

    assert (found(""), found(" lee "), found("12 oak"), found("nobody")) == (1, 1, 1, 0)


@pytest.mark.parametrize(("line1", "days_left", "counted"), [
    ("12 Oak Street", 0, True), ("12 Oak Street", -1, False), ("4 Elm Street", 30, False),
])
def test_the_hint_counts_only_others_still_verified_at_that_address(resident, clerk, line1, days_left, counted):
    neighbor = person(last_name="Roe")
    ask(neighbor, add(neighbor, line1=line1))
    approve(clerk)
    sql("UPDATE address_verifications SET expires_on = %s", today() + timedelta(days=days_left))
    ask(resident, add(resident))
    assert waiting(clerk)[0]["hints"] == (["Other people verified at this address: 1."] if counted else [])


def test_an_approval_given_on_leap_day_ends_on_february_28(rules, monkeypatch):
    from app.people import residency
    from app.db import pool

    monkeypatch.setattr(residency, "city_today", lambda conn: date(2028, 2, 29))
    with pool.connection() as conn:
        assert residency.last_day(conn, "owner") == date(2031, 2, 28)


def test_ten_requests_a_day_are_taken_and_no_more(resident):
    home = add(resident)
    for _ in range(10):
        ask(resident, home)
        ok(resident.delete(f"{ADDRESSES}/{home}/verification"))
    assert send(resident, home).status_code == 429


def test_a_file_of_exactly_the_largest_size_is_taken(resident):
    from app.storage import ADDRESS_PROOF

    file = ("bill.pdf", small_pdf(size=ADDRESS_PROOF.max_bytes), "application/pdf")
    ok(send(resident, add(resident), file=file), 201)


@pytest.mark.parametrize(("last_name", "customer"), [("", "Pat Lee"), ("Lee", " ")])
def test_the_hint_says_nothing_about_names_when_one_is_missing(clerk, last_name, customer):
    sql("INSERT INTO utility_accounts (account_number, customer_name, service_address) VALUES ('U-1', %s, '12 Oak St')", customer)
    someone = person(last_name=last_name)
    ask(someone, add(someone))
    assert waiting(clerk)[0]["hints"] == ["Utility account at this address."]
