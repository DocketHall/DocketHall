"""Utility actions that cannot be undone, or that email a group, ask first and say what they will do."""

import pytest

from tests.support.outbox import mail_settings
from tests.support.payments import import_batch, make_account, ok, sql, upload, upload_confirmed
from tests.support.questions import agree, question as asked

IMPORT = "/api/utilities/import-csv"
GENERATE = "/api/utilities/generate-bill"
CERTIFY = "/api/utilities/tax-certification/certify?year=2030"


def counts():
    return sql("SELECT (SELECT count(*) FROM municipal_bills), (SELECT count(*) FROM utility_accounts)")


def test_a_statement_import_says_how_many_and_how_much(admin_client):
    head = "account_number,customer_name,previous_balance,payments\n"
    text = head + "N-1,Pat,10,0\nN-2,Sam,2.50,0\n"
    before = counts()
    question = asked(upload(admin_client, IMPORT, text))
    assert question["title"] == "Create 2 statements from this file?"
    assert question["because"][:2] == ["They add up to $12.50.", "2 new accounts will be added."]
    assert "BATCH" not in str(question)  # the number is made anew on each try
    assert counts() == before
    assert ok(agree(admin_client, "POST", IMPORT, files={"file": ("a.csv", text, "text/csv")}), 201)["created_count"] == 2


def test_one_statement_is_named_as_one(admin_client):
    question = asked(upload(admin_client, IMPORT, "account_number,customer_name,previous_balance\nN-1,Pat,10\n"))
    assert (question["title"], question["because"][0]) == ("Create 1 statement from this file?", "It is $10.00.")


def test_an_import_where_no_row_can_be_billed_asks_nothing(admin_client):
    res = upload_confirmed(admin_client, IMPORT, "account_number,customer_name\n,Pat\n")
    assert ok(res, 201)["created_count"] == 0


def test_a_statement_that_replaces_an_unpaid_one_asks(admin_client):
    made = make_account(admin_client)
    body = {"account_id": made["id"], "line_items_override": [{"label": "Water", "amount": 20}]}
    first = ok(admin_client.post(GENERATE, json=body), 201)  # nothing to replace, so nothing to ask
    question = asked(admin_client.post(GENERATE, json=body))
    assert question["title"] == f"Replace {first['reference_number']} with a new statement?"
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", first["id"]) == ("unpaid",)
    ok(agree(admin_client, "POST", GENERATE, json=body), 201)
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", first["id"]) == ("rolled_over",)


def test_emailing_two_customers_asks_and_one_does_not(admin_client):
    mail_settings()
    two = import_batch(admin_client, rows=2, customer_email="pat@example.com")["batch_id"]
    question = asked(admin_client.post(f"/api/utilities/batches/{two}/email"))
    assert question["title"] == "Email 2 customers that their statement is ready?"
    one = import_batch(admin_client, rows=1, customer_email="pat@example.com")["batch_id"]
    assert "question" not in admin_client.post(f"/api/utilities/batches/{one}/email").json()


@pytest.mark.parametrize(("balance", "because"), [
    (45, ["Old Owner still owes $45.00, which stays on the closed account.", "This cannot be undone."]),
    (-12.5, ["Old Owner has a credit of $12.50, which stays on the closed account.", "This cannot be undone."]),
    (0, ["This cannot be undone."]),
])
def test_a_transfer_names_both_customers_and_the_debt(admin_client, balance, because):
    made = make_account(admin_client, customer_name="Old Owner")
    sql("UPDATE utility_accounts SET previous_balance_cents = %s WHERE id = %s", balance * 100, made["id"])
    question = asked(admin_client.post(f"/api/utilities/accounts/{made['id']}/transfer", json={"new_customer_name": "New Owner"}))
    assert question["title"] == f"Close account {made['account_number']} and open a new one for New Owner?"
    assert question["because"] == because
    assert sql("SELECT status FROM utility_accounts WHERE id = %s", made["id"]) == ("active",)


def test_deleting_an_account_asks(admin_client):
    made = make_account(admin_client)
    url = f"/api/utilities/accounts/{made['id']}"
    assert asked(admin_client.delete(url))["title"] == f"Delete utility account {made['account_number']}?"
    ok(agree(admin_client, "DELETE", url))
    assert sql("SELECT count(*) FROM utility_accounts WHERE id = %s", made["id"]) == (0,)


def test_certifying_names_the_number_the_total_and_who_is_left_out(admin_client):
    assert ok(admin_client.post(CERTIFY))["certified_count"] == 0  # nothing to certify, nothing to ask
    for parcel in ("P-1", "P-2", ""):
        made = make_account(admin_client)
        sql("UPDATE utility_accounts SET previous_balance_cents = 50000, parcel_id = %s WHERE id = %s", parcel, made["id"])
    question = asked(admin_client.post(CERTIFY))
    assert question["title"] == "Certify 2 accounts to 2030 property taxes?"
    assert "1 more account with no parcel ID will be left out." in question["because"]
    assert sql("SELECT count(*) FROM utility_accounts WHERE tax_certified_year = 2030") == (0,)
    assert ok(agree(admin_client, "POST", CERTIFY))["certified_count"] == 2


def test_approving_an_application_asks(admin_client):
    made = make_account(admin_client, customer_name="New Neighbour")
    sql("UPDATE utility_accounts SET status = 'pending' WHERE id = %s", made["id"])
    url = f"/api/utilities/accounts/{made['id']}/approve"
    assert asked(admin_client.post(url))["title"] == f"Approve account {made['account_number']} for New Neighbour?"
    assert sql("SELECT status FROM utility_accounts WHERE id = %s", made["id"]) == ("pending",)
    ok(agree(admin_client, "POST", url))
    assert sql("SELECT status FROM utility_accounts WHERE id = %s", made["id"]) == ("active",)
