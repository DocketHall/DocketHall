"""A records request is fulfilled with a file or a written reason, and its fee estimate is an amount."""

import pytest

from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql
from tests.support.questions import agree, question
from tests.support.uploads import limit_size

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
    assert ok(agree(admin_client, "PATCH", new_request(admin_client), json={"status": status}))["status"] == status


@pytest.mark.parametrize("fee", ["abc", "-5", "$10 to $20", "about $25"])
def test_a_fee_estimate_that_is_not_an_amount_is_refused(admin_client, fee):
    url = new_request(admin_client)
    res = admin_client.patch(url, json={"fee_estimate": fee})
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "fee_estimate"], res.text
    assert stored(url, "fee_estimate_cents") is None


@pytest.mark.parametrize(("fee", "shown"), [("$25.00", "$25.00"), ("1,250", "$1,250.00"), ("Free", "$0.00"), ("", "")])
def test_a_fee_estimate_is_one_amount_or_free(admin_client, fee, shown):
    url = new_request(admin_client)
    ok(admin_client.patch(url, json={"fee_estimate": "$9"}))
    assert ok(admin_client.patch(url, json={"fee_estimate": fee}))["fee_estimate"] == shown
    assert ok(admin_client.patch(url, json={"assigned_to": "clerk"}))["fee_estimate"] == shown


@pytest.mark.parametrize(("status", "told"), [("ready", 1), ("fulfilled", 1), ("denied", 0)])
def test_a_first_file_added_after_the_answer_is_emailed_once(admin_client, monkeypatch, status, told):
    sent = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, subject, body, **kw: sent.append(body))
    url = new_request(admin_client)
    sql("UPDATE public_records_requests SET requester_email = 'pat@example.com' WHERE id = %s", int(url.rsplit("/", 1)[1]))
    ok(agree(admin_client, "PATCH", url, json={"status": status, "response_notes": "Being copied."}))
    sent.clear()

    for _ in range(2):
        ok(agree(admin_client, "POST", f"{url}/fulfillment-file", files={"file": ("wells.txt", b"Safe to drink", "text/plain")}))

    assert ["A file is waiting for you" in body for body in sent] == [True] * told


def test_a_file_that_cannot_be_an_answer_is_refused(admin_client, monkeypatch):
    url = new_request(admin_client)
    damaged = "This PDF is damaged and cannot be opened. Save or export it again, then add the new copy."
    for name, raw, reason in (
        ("a.pdf", b"%PDF-1.7\nnot really", damaged),
        ("a.docx", b"not a document", "File is not a valid DOCX"),
        ("a.pptx", b"PK\x03\x04", "Send a PDF, PNG, JPG, WEBP, GIF, HEIC, DOC, DOCX, XLS, XLSX, CSV, TXT or ZIP file"),
    ):
        sent = admin_client.post(f"{url}/fulfillment-file", files={"file": (name, raw)})
        assert (sent.status_code, sent.json()["detail"]) == (400, reason)
    limit_size(monkeypatch, "RECORD_FILE", 10)
    for raw, status in ((b"", 400), (b"x" * 11, 413), (b"x" * 10, 200)):
        assert admin_client.post(f"{url}/fulfillment-file", files={"file": ("a.txt", raw)}).status_code == status


def test_staff_are_asked_once_before_a_file_that_some_people_cannot_read(admin_client, monkeypatch):
    from fastapi import HTTPException

    from app.modules.records import files
    from tests.support.pdf_files import small_pdf

    url = new_request(admin_client)

    def asked(name, raw):
        said = question(admin_client.post(f"{url}/fulfillment-file", files={"file": (name, raw)}))
        assert stored(url, "status") == "submitted"  # and nothing was sent
        return said

    zipped = asked("A.ZIP", b"PK\x05\x06")
    assert zipped["title"] == "Send A.ZIP although some people may not be able to read it?"
    assert zipped["because"] == ["DocketHall cannot check the files inside a ZIP file."]
    assert asked("a.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")["because"] == ["This is an old type of file (.doc), which cannot be checked."]
    assert asked("a.pdf", small_pdf())["because"]

    def busy(*_args, **_kwargs):
        raise HTTPException(status_code=503, detail="The checker is busy.")

    with monkeypatch.context() as patched:
        patched.setattr(files, "problems_in", busy)
        assert asked("a.pdf", small_pdf())["because"] == ["The file could not be checked. The checker is busy."]

    first = ok(agree(admin_client, "POST", f"{url}/fulfillment-file", files={"file": ("a.pdf", small_pdf())}))
    assert (first["fulfillment_filename"], first["status"]) == ("a.pdf", "ready")
    # A replacement asks one question about both: agreeing to it is enough.
    replaced = question(admin_client.post(f"{url}/fulfillment-file", files={"file": ("B.ZIP", b"PK\x05\x06")}))
    assert replaced["title"] == "Replace a.pdf with B.ZIP?"
    assert replaced["because"][1] == (
        "The requester is not emailed about the new one. "
        "Some people may not be able to read the new file: DocketHall cannot check the files inside a ZIP file."
    )
    assert ok(agree(admin_client, "POST", f"{url}/fulfillment-file", files={"file": ("B.ZIP", b"PK\x05\x06")}))["fulfillment_filename"] == "B.ZIP"
    readable = question(admin_client.post(f"{url}/fulfillment-file", files={"file": ("c.txt", b"No records match.")}))
    assert readable["because"][1:] == ["The requester is not emailed about the new one."]


def test_a_denial_asks_first_and_every_answer_says_who_was_emailed(admin_client):
    mail_settings()
    url = new_request(admin_client)
    sql("UPDATE public_records_requests SET requester_email = 'pat@example.com'")
    assert ok(admin_client.patch(url, json={"status": "in_review"}))["told"] == ""
    assert ok(admin_client.patch(url, json={"status": "ready"}))["told"] == "pat@example.com was emailed."
    asked = question(admin_client.patch(url, json={"status": "denied"}))
    assert asked["title"].startswith("Deny records request ")
    assert asked["because"][1:] == [
        "pat@example.com is emailed that it is denied.",
        "There are no Response Notes, so they are told that no reason was written down. To give one, write it there first."]
    assert len(question(admin_client.patch(url, json={"status": "denied", "response_notes": "Exempt"}))["because"]) == 2
    assert sql("SELECT status FROM public_records_requests") == ("ready",)
    assert ok(agree(admin_client, "PATCH", url, json={"status": "denied"}))["told"] == "pat@example.com was emailed."
    assert ok(admin_client.patch(url, json={"status": "denied"}))["told"] == ""


def test_only_replacing_an_answer_asks_because_the_earlier_file_is_gone(admin_client):
    url = new_request(admin_client)

    def send(name):
        return admin_client.post(f"{url}/fulfillment-file", files={"file": (name, b"Safe", "text/plain")})

    assert ok(send("one.txt"))["told"] == "No email address was given, so tell them yourself."
    assert question(send("two.txt"))["title"] == "Replace one.txt with two.txt?"
    assert sql("SELECT fulfillment_filename FROM public_records_requests") == ("one.txt",)


@pytest.mark.parametrize(("status", "open_still"), [("in_review", True), ("fulfilled", False), ("denied", False)])
def test_deleting_a_request_says_when_it_is_not_answered(admin_client, status, open_still):
    url = new_request(admin_client)
    sql("UPDATE public_records_requests SET status = %s, due_date = '2027-01-05'", status)
    lines = question(admin_client.delete(url))["because"]
    assert lines == ["It is not answered yet, and an answer is due by 5 Jan 2027. The requester is not told."] * open_still + ["This cannot be undone."]
