"""An upload does not drop what an account owes, and says which accounts it created."""

from tests.support.payments import account, make_account, ok, sql, upload_confirmed
from tests.support.questions import agree

IMPORT = "/api/utilities/import-csv"


def _upload(admin, *rows):
    text = "account_number,customer_name,previous_balance\n" + "\n".join(f"{n},Pat Payer,{balance}" for n, balance in rows)
    return ok(upload_confirmed(admin, IMPORT, text), 201)


def test_a_balance_below_what_is_owed_is_refused(admin_client):
    owing = make_account(admin_client, "OWE-1", previous_balance=80)
    done = _upload(admin_client, ("OWE-1", "0.00"))
    [refused] = done["errors"]
    assert done["created_count"] == 0
    assert "owes $80.00" in refused["error"] and "$0.00" in refused["error"]
    assert account(owing["id"])["previous_balance"] == 80


def test_the_balance_owed_or_a_blank_is_carried_over(admin_client):
    first = make_account(admin_client, "OWE-2", previous_balance=80)
    second = make_account(admin_client, "OWE-3", previous_balance=80)
    done = _upload(admin_client, ("OWE-2", "80.00"), ("OWE-3", ""))
    assert done["errors"] == []
    assert [account(a["id"])["previous_balance"] for a in (first, second)] == [80, 80]


def test_an_account_owing_nothing_takes_a_typed_credit(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"fixed_charges": [{"label": "Service", "amount": 20}]}))
    make_account(admin_client, "OWE-4")
    assert _upload(admin_client, ("OWE-4", "-5"))["errors"] == []


def test_a_typed_bill_cannot_drop_part_of_the_balance(admin_client):
    made = make_account(admin_client, previous_balance=80)
    url = "/api/utilities/generate-bill"
    refused = agree(admin_client, "POST", url, json={"account_id": made["id"], "previous_balance": 20})
    assert refused.status_code == 400 and "owes $80.00" in refused.json()["detail"]
    ok(agree(admin_client, "POST", url, json={"account_id": made["id"], "previous_balance": 80}), 201)


def test_the_result_names_the_accounts_the_file_created(admin_client):
    make_account(admin_client, "KNOWN-1")
    done = _upload(admin_client, ("KNOWN-1", ""), ("TYPO-1", ""))
    assert done["new_accounts"] == ["TYPO-1"]
    logged = sql("SELECT summary FROM core_audit_log WHERE action = 'utilities.import_csv'")[0]
    assert logged.endswith("; created 1 new account(s)")
    assert _upload(admin_client, ("TYPO-1", ""))["new_accounts"] == []


def test_the_template_does_not_show_a_typed_balance_to_copy(admin_client):
    import csv
    import io

    rows = list(csv.DictReader(io.StringIO(admin_client.get("/api/utilities/csv-template").text)))
    assert [r["previous_balance"] for r in rows] == ["", ""]
