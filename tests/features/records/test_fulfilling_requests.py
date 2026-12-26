"""A records request is fulfilled with a file or a written reason, and its fee estimate is an amount."""

import pytest

from tests.support.payments import ok, sql

URL = "/api/records/requests"


def new_request(admin) -> str:
    number = ok(admin.post(f"{URL}/public", json={"subject": "Well tests"}), 201)["request_number"]
    (found,) = ok(admin.get(URL, params={"q": number}))
    return f"{URL}/{found['id']}"


def stored(url, column):
    return sql(f"SELECT {column} FROM public_records_requests WHERE id = %s", int(url.rsplit('/', 1)[1]))[0]


def refused_for_no_answer(res):
    assert res.status_code == 400 and "Response Notes" in res.text, res.text
    assert res.json()["detail"][0]["loc"] == ["body", "response_notes"]


@pytest.mark.parametrize("notes", [None, "   "])
def test_a_request_is_not_fulfilled_with_neither_a_file_nor_a_reason(admin_client, notes):
    url = new_request(admin_client)
    refused_for_no_answer(admin_client.patch(url, json={"status": "fulfilled", **({} if notes is None else {"response_notes": notes})}))
    assert (stored(url, "status"), stored(url, "fulfilled_at")) == ("submitted", None)


def test_a_written_reason_fulfils_a_request_and_cannot_then_be_removed(admin_client):
    url = new_request(admin_client)
    ok(admin_client.patch(url, json={"status": "fulfilled", "response_notes": "No matching records."}))
    refused_for_no_answer(admin_client.patch(url, json={"response_notes": ""}))
    assert stored(url, "response_notes") == "No matching records."
    ok(admin_client.patch(url, json={"assigned_to": "clerk"}))


def test_a_file_fulfils_a_request_without_notes(admin_client):
    url = new_request(admin_client)
    ok(admin_client.post(f"{url}/fulfillment-file", files={"file": ("wells.txt", b"Safe to drink", "text/plain")}))
    assert ok(admin_client.patch(url, json={"status": "fulfilled"}))["status"] == "fulfilled"


@pytest.mark.parametrize("status", ["in_review", "ready", "denied"])
def test_other_statuses_need_no_file(admin_client, status):
    assert ok(admin_client.patch(new_request(admin_client), json={"status": status}))["status"] == status


@pytest.mark.parametrize("fee", ["abc", "-5", "$10 to $20", "about $25"])
def test_a_fee_estimate_that_is_not_an_amount_is_refused(admin_client, fee):
    url = new_request(admin_client)
    res = admin_client.patch(url, json={"fee_estimate": fee})
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "fee_estimate"], res.text
    assert not stored(url, "fee_estimate")


@pytest.mark.parametrize("fee", ["$25.00", "1,250", "Free", ""])
def test_a_fee_estimate_is_one_amount_or_free(admin_client, fee):
    assert ok(admin_client.patch(new_request(admin_client), json={"fee_estimate": fee}))["fee_estimate"] == fee


@pytest.mark.parametrize(("status", "told"), [("ready", 1), ("fulfilled", 1), ("denied", 0)])
def test_a_first_file_added_after_the_answer_is_emailed_once(admin_client, monkeypatch, status, told):
    sent = []
    monkeypatch.setattr("app.mail.send_direct_email", lambda to, subject, body, **kw: sent.append(body))
    url = new_request(admin_client)
    sql("UPDATE public_records_requests SET requester_email = 'pat@example.com' WHERE id = %s", int(url.rsplit("/", 1)[1]))
    ok(admin_client.patch(url, json={"status": status, "response_notes": "Being copied."}))
    sent.clear()

    for _ in range(2):
        ok(admin_client.post(f"{url}/fulfillment-file", files={"file": ("wells.txt", b"Safe to drink", "text/plain")}))

    assert ["A file is waiting for you" in body for body in sent] == [True] * told
