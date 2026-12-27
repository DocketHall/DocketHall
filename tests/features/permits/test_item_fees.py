"""What each catalog item charges on submission, and the escrow it needs before issuance."""

import uuid

import pytest

from app.db import pool
from app.modules.permits.migrations import _one_amount_for_each_item
from tests.support.payments import sql
from tests.support.questions import agree


def _apply(client, admin, *, type_fields=None, **use_fields):
    tag = uuid.uuid4().hex[:8]
    ptype = admin.post("/api/permits/admin/types", json={"name": f"Type {tag}", **(type_fields or {})})
    assert ptype.status_code == 201, ptype.text
    use = admin.post("/api/permits/admin/uses", json={"permit_type_id": ptype.json()["id"], "name": f"Use {tag}", **use_fields})
    assert use.status_code == 201, use.text
    res = client.post("/api/permits", json={
        "permit_type_id": ptype.json()["id"], "permit_use_id": use.json()["id"], "applicant_name": "Pat Builder",
        "property_address": f"{tag} Elm St", "accepted_terms": True,
    })
    assert res.status_code == 201, res.text
    return res.json(), use.json()


CATEGORY = {"pricing_mode": "base_plus_review", "base_fee_cents": 2950, "state_surcharge_cents": 100}


@pytest.mark.parametrize("type_fields, item_fee, due", [
    (CATEGORY, None, 3050),
    (CATEGORY, 20000, 20100),
    (CATEGORY, 0, 0),
    ({"pricing_mode": "quote_required"}, 20000, 20000),
])
def test_item_charge_replaces_the_category_fee(admin_client, applicant_client, type_fields, item_fee, due):
    permit, _ = _apply(applicant_client, admin_client, type_fields=type_fields, fee_amount="$75.00", upfront_fee_cents=item_fee)
    assert permit["fee_summary"]["balance_due_cents"] == due


@pytest.mark.parametrize("listed, due, shown", [
    ("$1,000.00", 100000, "$1,000.00"),
    ("40/yr", 4000, "40/yr"),
    ("Free", 0, "Free"),
    ("", 0, ""),
])
def test_the_listed_fee_is_billed_and_the_note_is_only_read(admin_client, applicant_client, listed, due, shown):
    permit, use = _apply(applicant_client, admin_client, fee_amount=f" {listed} ", fee_note=" $5 more for a corner lot ")
    assert permit["fee_summary"]["balance_due_cents"] == due
    assert permit["fee_amount"] == listed
    assert (use["fee_amount"], use["fee_note"]) == (listed, "$5 more for a corner lot")
    assert use["fee_text"] == (f"{shown} · " if shown else "") + "$5 more for a corner lot"


@pytest.mark.parametrize("wrong", ["-50", "abc", "1,23", "Varies", "$150.00 + $100.00/hr", "$50.00 + $20.00 deposit"])
def test_a_listed_fee_is_one_amount(admin_client, applicant_client, wrong):
    _, use = _apply(admin_client, admin_client, fee_amount="$75.00")
    url = "/api/permits/admin/uses"
    refusals = [
        admin_client.post(url, json={"permit_type_id": use["permit_type_id"], "name": "Pier", "fee_amount": wrong}),
        admin_client.patch(f"{url}/{use['id']}", json={"fee_amount": wrong}),
    ]
    for res in refusals:
        assert res.status_code == 400, res.text
        assert res.json()["detail"][0]["loc"] == ["body", "fee_amount"]
    assert sql("SELECT fee_amount FROM permit_uses WHERE permit_type_id = %s", use["permit_type_id"]) == ("$75.00",)


def test_what_was_written_in_the_fee_becomes_its_note(admin_client):
    """A stored "-50" was shown to the public, and the permit was charged the fee of its category."""
    kept = {"$75": ("$75", ""), "$40.00/yr": ("$40.00/yr", ""), "$150 + $100/hr": ("", "$150 + $100/hr"), "-50": ("", ""), "1,23": ("", "")}
    ids = {}
    for fee in kept:
        ids[fee] = _apply(admin_client, admin_client)[1]["id"]
        sql("UPDATE permit_uses SET fee_amount = %s WHERE id = %s", fee, ids[fee])
    for _ in range(2):  # a restore may do it again
        with pool.connection() as conn:
            _one_amount_for_each_item(conn)
        assert {fee: tuple(sql("SELECT fee_amount, fee_note FROM permit_uses WHERE id = %s", ids[fee])) for fee in kept} == kept


def test_item_charge_can_be_cleared_without_touching_other_fields(admin_client):
    _, use = _apply(admin_client, admin_client, upfront_fee_cents=5000, escrow_cents=1000)
    url = f"/api/permits/admin/uses/{use['id']}"
    assert admin_client.patch(url, json={"name": "Renamed"}).json()["upfront_fee_cents"] == 5000
    cleared = admin_client.patch(url, json={"upfront_fee_cents": None}).json()
    assert (cleared["upfront_fee_cents"], cleared["escrow_cents"]) == (None, 1000)
    assert admin_client.patch(url, json={"escrow_cents": -1}).status_code == 422


def test_escrow_is_required_before_issuance_and_stays_out_of_the_fee(admin_client, applicant_client):
    permit, _ = _apply(applicant_client, admin_client, upfront_fee_cents=0, escrow_cents=350000)
    url = f"/api/permits/{permit['id']}"
    summary = permit["fee_summary"]
    assert (summary["escrow_due_cents"], summary["balance_due_cents"]) == (350000, 0)
    refused = admin_client.patch(url, json={"status": "issued"})
    assert refused.status_code == 409 and "$3,500.00" in refused.json()["detail"]

    deposit = {"entry_type": "escrow_deposit", "description": "Check", "amount_dollars": 3500}
    assert agree(admin_client, "POST", f"{url}/fees", json=deposit).status_code == 201
    assert admin_client.patch(url, json={"status": "issued"}).status_code == 200
    release = {"entry_type": "escrow_refund", "description": "Released", "amount_dollars": 3500}
    after = agree(admin_client, "POST", f"{url}/fees", json=release).json()["fee_summary"]
    assert (after["escrow_held_cents"], after["escrow_due_cents"]) == (0, 0)


@pytest.mark.parametrize("described", ["$150 + $100/hr after 1 hr", "$120 + $3,500 refundable escrow"])
def test_a_described_fee_is_never_charged(admin_client, applicant_client, described):
    """The text can be on a permit from an old draft or an import. It was read as $250.00 and $3,620.00."""
    permit, _ = _apply(applicant_client, admin_client, fee_amount="$75.00")
    sql("UPDATE permits SET fee_amount = %s WHERE id = %s", described, permit["id"])
    url = f"/api/permits/{permit['id']}"
    summary = admin_client.get(url).json()["fee_summary"]
    assert (summary["fees_assessed_cents"], summary["balance_due_cents"]) == (0, 0)
    payment = {"entry_type": "escrow_deposit", "description": "Check", "amount_dollars": 10}
    after = agree(admin_client, "POST", f"{url}/fees", json=payment)
    assert after.json()["fee_summary"]["fees_assessed_cents"] == 0, after.text
