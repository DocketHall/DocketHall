"""A payment larger than a permit's balance is confirmed first, and then shown."""

from tests.support.questions import agree
from tests.support.payments import make_permit, ok


def _pay(admin, permit, amount):
    return agree(admin, "POST", f"/api/permits/{permit['id']}/fees", json={
        "entry_type": "payment", "description": "Check", "amount_dollars": amount})


def test_an_overpayment_is_refused_until_confirmed(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$151.00")
    refused = admin_client.post(f"/api/permits/{permit['id']}/fees", json={
        "entry_type": "payment", "description": "Check", "amount_dollars": 500})
    assert refused.status_code == 409
    assert "A payment of $500.00 is more than the $151.00 still owed" in refused.json()["detail"]
    kept = ok(admin_client.get(f"/api/permits/{permit['id']}"))
    assert kept["fee_summary"]["payments_cents"] == 0

    paid = ok(_pay(admin_client, permit, 500), 201)["fee_summary"]
    assert (paid["balance_due_cents"], paid["overpaid_cents"]) == (0, 34900)
    assert "$349.00" in _receipt(admin_client, permit)


def test_paying_what_is_owed_is_not_an_overpayment(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$151.00")
    paid = ok(_pay(admin_client, permit, 151), 201)["fee_summary"]
    assert paid["overpaid_cents"] == 0
    assert "Overpaid" not in _receipt(admin_client, permit)


def test_a_waiver_larger_than_the_fee_is_not_money_overpaid(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$50.00")
    url = f"/api/permits/{permit['id']}/fees"
    for name, dollars in (("Review", 50), ("Copies", 10)):
        copies = ok(agree(admin_client, "POST", url, json={"entry_type": "fee", "description": name, "amount_dollars": dollars}), 201)["fee_entries"][-1]
    waiver = {"entry_type": "waiver", "description": "Forgiven"}
    assert agree(admin_client, "POST", url, json={**waiver, "amount_dollars": 60.01}).status_code == 400
    ok(agree(admin_client, "POST", url, json={**waiver, "amount_dollars": 60}), 201)
    out = ok(agree(admin_client, "DELETE", f"{url}/{copies['id']}"))
    assert out["fee_summary"]["overpaid_cents"] == 0


def _receipt(admin, permit):
    import io

    from pypdf import PdfReader

    res = admin.get(f"/api/permits/{permit['id']}/receipt")
    assert res.status_code == 200, res.text
    return "".join(page.extract_text() for page in PdfReader(io.BytesIO(res.content)).pages)
