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
"""Applying for a utility account, and what staff may do with accounts."""

import json
import pytest

from tests.support.payments import account, clerk, make_account, make_bill, meanwhile, ok, sql
from tests.support.questions import agree

ACCOUNTS = "/api/utilities/accounts"
APPLY = f"{ACCOUNTS}/apply"


def apply(client, address="1 Main St", email="pat@example.com", **over):
    return client.post(APPLY, json={"customer_name": "Pat", "customer_email": email, "service_address": address, **over})


def pending(admin, **over):
    return make_account(admin, status="pending", **over)


def approve(admin, made, **params):
    return admin.post(f"{ACCOUNTS}/{made['id']}/approve", params=params)


def transfer(admin, made, **over):
    return agree(admin, "POST", f"{ACCOUNTS}/{made['id']}/transfer", json={"new_customer_name": "New Owner", **over})


def test_one_person_can_have_three_applications_waiting_for_an_address(admin_client, applicant_client):
    for n in range(3):
        ok(apply(applicant_client, email=f"p{n}@example.com"), 201)
    refused = apply(applicant_client, "1 MAIN st", "p4@example.com")
    assert refused.status_code == 429 and "address" in refused.json()["detail"]
    ok(apply(applicant_client, "2 Main St", "p4@example.com"), 201)
    ok(apply(admin_client), 201)  # staff are not limited


def test_one_person_can_have_ten_applications_waiting(applicant_client):
    for n in range(10):
        ok(apply(applicant_client, f"{n} Main St", f"p{n}@example.com"), 201)
    refused = apply(applicant_client, "11 Main St", "new@example.com")
    assert refused.status_code == 429 and "10 applications" in refused.json()["detail"]


def test_what_others_typed_does_not_hold_up_an_application(applicant_client):
    stranger = clerk("permits.submit")
    for _ in range(3):
        ok(apply(stranger), 201)
    for n in range(7):
        ok(apply(stranger, f"{n} Oak St"), 201)
    assert apply(stranger, "9 Oak St").status_code == 429
    ok(apply(applicant_client), 201)  # the same address and email


def test_a_reviewed_application_no_longer_counts(admin_client, applicant_client):
    made = [ok(apply(applicant_client), 201) for _ in range(3)]
    ok(agree(admin_client, "POST", f"{ACCOUNTS}/{made[0]['id']}/approve"))
    ok(apply(applicant_client), 201)


@pytest.mark.parametrize(("waiting", "address"), [(2, "1 Main St"), (9, "99 Oak St")])
def test_applications_sent_at_the_same_moment_are_counted_too(applicant_client, waiting, address):
    for n in range(waiting):
        ok(apply(applicant_client, address if waiting == 2 else f"{n} Main St"), 201)
    user_id = sql("SELECT applicant_user_id FROM utility_accounts WHERE status = 'pending' LIMIT 1")[0]
    # Another application of theirs takes its turn, and is saved while this one waits.
    res = meanwhile(
        "WITH turn AS MATERIALIZED (SELECT pg_advisory_xact_lock(hashtext(%s))) "
        "INSERT INTO utility_accounts (account_number, status, service_address, applicant_user_id) "
        "SELECT 'APP-FIRST', 'pending', %s, %s FROM turn",
        (f"util_app_user:{user_id}", address, user_id), lambda: apply(applicant_client, address),
    )
    assert res.status_code == 429


def test_applications_can_be_switched_off(applicant_client):
    sql("UPDATE site_settings SET home_hidden_cards = to_jsonb(ARRAY['utilities']) WHERE id = 1")
    assert apply(applicant_client).status_code == 404
    ok(apply(clerk("utilities.manage")), 201)


def test_demo_sites_take_no_applications(applicant_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert apply(applicant_client).status_code == 403


@pytest.mark.parametrize("over", [{"notes": "x" * 2001}, {"customer_name": "x" * 161}, {"service_address": ""}])
def test_an_application_has_size_limits(applicant_client, over):
    assert apply(applicant_client, **over).status_code == 422


def test_every_form_checks_the_email_address(admin_client, applicant_client):
    made = make_account(admin_client)
    answers = [
        apply(applicant_client, email="not-an-address"),
        transfer(admin_client, made, new_customer_email="not-an-address"),
        admin_client.patch(f"{ACCOUNTS}/{made['id']}", json={"customer_email": "not-an-address"}),
        admin_client.post(ACCOUNTS, json={"account_number": "X-1", "customer_name": "Pat", "customer_email": "not-an-address"}),
        agree(admin_client, "POST", "/api/utilities/generate-bill", json={"account_id": made["id"], "customer_email": "not-an-address"}),
    ]
    assert [r.status_code for r in answers] == [422] * 5
    said = [(problem["loc"][-1], problem["msg"]) for r in answers for problem in r.json()["detail"]]
    words = "Value error, Please enter a valid email address"
    assert said == [(name, words) for name in ("customer_email", "new_customer_email", *["customer_email"] * 3)]
    assert account(made["id"])["status"] == "active"


def test_an_account_has_a_known_status(admin_client):
    made = make_account(admin_client)
    assert admin_client.patch(f"{ACCOUNTS}/{made['id']}", json={"status": "deleted"}).status_code == 400
    assert ok(admin_client.patch(f"{ACCOUNTS}/{made['id']}", json={"status": "closed"}))["status"] == "closed"


def test_an_account_number_is_used_once_whatever_its_case(admin_client):
    import psycopg

    made, other = make_account(admin_client, "ELM-1"), make_account(admin_client, "ELM-2")
    assert admin_client.post(ACCOUNTS, json={"account_number": "elm-1", "customer_name": "Pat"}).status_code == 409
    assert transfer(admin_client, other, new_account_number="elm-1").status_code == 409
    assert account(other["id"])["status"] == "active"  # the refused transfer did not close it
    with pytest.raises(psycopg.errors.UniqueViolation):
        sql("UPDATE utility_accounts SET account_number = 'elm-2' WHERE id = %s", made["id"])


@pytest.mark.parametrize("how", ["create", "transfer"])
def test_a_number_taken_at_the_same_moment_is_reported(admin_client, how):
    made = make_account(admin_client)
    res = meanwhile(
        "INSERT INTO utility_accounts (account_number) VALUES ('ELM-9')", (),
        lambda: transfer(admin_client, made, new_account_number="ELM-9") if how == "transfer"
        else admin_client.post(ACCOUNTS, json={"account_number": "ELM-9", "customer_name": "Pat"}),
    )
    assert res.status_code == 409 and "ELM-9 already exists" in res.json()["detail"]
    assert account(made["id"])["status"] == "active"


def test_an_account_transferred_at_the_same_moment_is_not_transferred_again(admin_client):
    made = make_account(admin_client)
    res = meanwhile("UPDATE utility_accounts SET status = 'closed' WHERE id = %s", (made["id"],), lambda: transfer(admin_client, made))
    assert res.status_code == 400 and "already closed" in res.json()["detail"]
    assert sql("SELECT count(*) FROM utility_accounts WHERE transferred_from_account_id = %s", made["id"])[0] == 0


def test_an_application_decided_at_the_same_moment_is_not_approved_again(admin_client):
    made = pending(admin_client)
    res = meanwhile("UPDATE utility_accounts SET status = 'closed' WHERE id = %s", (made["id"],), lambda: approve(admin_client, made))
    assert res.status_code == 400
    assert account(made["id"])["status"] == "closed"


def test_approval_sees_a_charge_made_to_the_old_account_at_the_same_moment(admin_client):
    old = make_account(admin_client, meter_id="M-1")
    new = pending(admin_client, meter_id="M-1")
    asked = approve(admin_client, new).json()["question"]
    agreed = {"X-Confirmed": json.dumps({asked["key"]: {"seen": asked["seen"]}})}
    res = meanwhile("UPDATE utility_accounts SET previous_balance_cents = 5000 WHERE id = %s", (old["id"],),
                    lambda: admin_client.post(f"{ACCOUNTS}/{new['id']}/approve", headers=agreed))
    assert res.status_code == 409 and "$50.00" in res.json()["detail"]
    assert (account(old["id"])["status"], account(new["id"])["status"]) == ("active", "pending")


@pytest.mark.parametrize("status", ["unpaid", "partial"])
def test_an_account_that_owes_money_cannot_be_deleted(admin_client, status):
    made = make_account(admin_client)
    bill = make_bill(admin_client, bill_type="utility", account_number=made["account_number"].lower())
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    url = f"{ACCOUNTS}/{made['id']}"
    assert admin_client.delete(url).status_code == 409
    sql("UPDATE municipal_bills SET payment_status = 'paid' WHERE id = %s", bill["id"])
    ok(agree(admin_client, "DELETE", url))


def test_an_account_certified_to_taxes_cannot_be_deleted(admin_client):
    made, racing = make_account(admin_client), make_account(admin_client)
    certify = "UPDATE utility_accounts SET tax_certified_year = 2026 WHERE id = %s"
    sql(certify, made["id"])
    assert admin_client.delete(f"{ACCOUNTS}/{made['id']}").status_code == 409
    res = meanwhile(certify, (racing["id"],), lambda: admin_client.delete(f"{ACCOUNTS}/{racing['id']}"))
    assert res.status_code == 409
    assert account(made["id"]) and account(racing["id"])


def test_demo_sites_keep_their_accounts(admin_client, monkeypatch):
    made = make_account(admin_client)
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.delete(f"{ACCOUNTS}/{made['id']}").status_code == 403
