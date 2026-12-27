"""A meter reading that goes backwards is checked before anyone is billed."""

import pytest

from tests.support.payments import make_account, ok, sql, upload_confirmed
from tests.support.questions import agree

HEADER = "account_number,customer_name,prev_read,cur_read,total_consumption\n"


@pytest.fixture(autouse=True)
def rates(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"water_rate_per_unit": 1, "sewer_rate_per_unit": 1}))


def _billed():
    return sql("SELECT COUNT(*) FROM municipal_bills")[0]


def test_an_imported_reading_lower_than_the_last_is_not_billed(admin_client):
    rows = "BACK-1,Pat Payer,5000,4000,\nSAME-1,Sam Payer,5000,5000,\nNEW-1,Lee Payer,9000,100,300\n"
    done = ok(upload_confirmed(admin_client, "/api/utilities/import-csv", HEADER + rows), 201)
    assert [b["account_number"] for b in done["bills"]] == ["SAME-1", "NEW-1"]
    [refused] = done["errors"]
    assert refused["account_number"] == "BACK-1" and "lower than the previous reading" in refused["error"]


@pytest.mark.parametrize(("reading", "over", "status"), [
    ({"prev_read": 5000, "cur_read": 4000}, {}, 400),
    ({"prev_read": 5000, "cur_read": 5000}, {}, 201),
    ({"prev_read": 9000, "cur_read": 100, "consumption": 300}, {}, 201),
    ({"prev_read": 9000, "cur_read": 100}, {"total_consumption": 300}, 201),
])
def test_a_typed_backwards_reading_needs_the_usage(admin_client, reading, over, status):
    made = make_account(admin_client)
    before = _billed()
    res = agree(admin_client, "POST", "/api/utilities/generate-bill", json={"account_id": made["id"], "meter_readings": [reading], **over})
    assert res.status_code == status, res.text
    assert _billed() == before + (status == 201)
