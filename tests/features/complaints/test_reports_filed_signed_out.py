"""Complaints and 311 requests sent before signing in reach the account with the same verified email."""
import uuid

from tests.support.accounts import make_user, sign_in
from tests.support.payments import ok, sql


def an_address() -> str:
    return f"{uuid.uuid4().hex[:8]}@example.com"


def file_signed_out(client, email, **over) -> dict:
    return ok(client.post("/api/complaints/public", json={
        "conduct_description": "Couch left on the curb", "complainant_email": email, **over}))


def mine(client) -> set[str]:
    return {c["complaint_number"] for c in ok(client.get("/api/complaints/mine"))["items"]}


def verify(client, user):
    """What the link in the email sends."""
    from app.auth.sessions import issue_email_verification_token
    from app.db import pool

    with pool.connection() as conn:
        body = issue_email_verification_token(conn, user["id"], user["username"], user["email"], "http://localhost")[2]
    ok(client.post("/api/email-verification/confirm", json={"token": body.split("verify_email=")[1].split()[0]}))


def test_a_complaint_filed_before_signing_up_appears_once_the_address_is_verified(anon_client):
    email = an_address()
    filed = file_signed_out(anon_client, email.upper())["complaint_number"]
    other = file_signed_out(anon_client, an_address())["complaint_number"]
    user = make_user(email=email)
    client = sign_in(user["username"])
    assert mine(client) == set()
    verify(client, user)
    assert mine(client) == {filed}
    assert other not in mine(client)


def test_verifying_takes_nothing_from_another_account(anon_client):
    email = an_address()
    first = make_user(email=an_address(), email_verified=True)
    filed = ok(sign_in(first["username"]).post("/api/complaints", json={
        "conduct_description": "Dumped tires", "complainant_name": first["username"], "complainant_email": email,
    }))["complaint_number"]
    user = make_user(email=email)
    client = sign_in(user["username"])
    verify(client, user)
    assert mine(client) == set()
    assert filed in mine(sign_in(first["username"]))


def test_a_complaint_filed_signed_out_by_an_account_holder_appears_at_once(anon_client):
    user = make_user(email=an_address(), email_verified=True)
    filed = file_signed_out(anon_client, user["email"])
    assert mine(sign_in(user["username"])) == {filed["complaint_number"]}
    # Whoever filed it can still add their photo, although it now belongs to the account.
    res = anon_client.post(
        f"/api/complaints/{filed['id']}/documents", data={"upload_token": filed["upload_token"]},
        files={"file": ("photo.txt", b"evidence", "text/plain")},
    )
    assert res.status_code == 200, res.text


def test_only_a_verified_active_resident_is_given_complaints(anon_client):
    unverified = make_user(email=an_address())
    inactive = make_user(email=an_address(), email_verified=True, is_active=False)
    clerk = make_user("admin", email=an_address(), email_verified=True)
    blank = make_user(email="", email_verified=True)
    for user in (unverified, inactive, clerk):
        file_signed_out(anon_client, user["email"])
    file_signed_out(anon_client, "")
    owners = [user["id"] for user in (unverified, inactive, clerk, blank)]
    assert sql("SELECT count(*) FROM complaints WHERE complainant_user_id = ANY(%s)", owners)[0] == 0


def test_311_requests_are_listed_on_the_account_with_the_verified_address(anon_client):
    email = an_address()
    send = lambda **over: ok(anon_client.post("/api/complaints/work-orders/public", json={  # noqa: E731
        "category": "Streetlight", "location": "4 Birch Rd", "description": "Lamp out", **over}), 201)
    number = send(reporter_email=email.upper())["work_order_number"]
    send(reporter_email=an_address())
    send()
    user = make_user(email=email)
    client = sign_in(user["username"])

    def listed():
        lists = ok(client.get("/api/my-account/summary"))["module_lists"]
        return [item for part in lists if part["id"] == "complaints" for item in part["items"]]

    assert listed() == []
    sql("UPDATE users SET email_verified = TRUE WHERE id = %s", user["id"])
    assert listed() == [
        {"title": f"311 request {number}", "detail": "Streetlight · 4 Birch Rd", "status": "open", "href": "",
         "status_kind": "work_order_status"}
    ]


def test_my_reports_lists_the_311_requests_sent_with_the_verified_address(anon_client):
    email = an_address()
    send = lambda **over: ok(anon_client.post("/api/complaints/work-orders/public", json={  # noqa: E731
        "category": "Streetlight", "location": "4 Birch Rd", "description": "Lamp out", **over}), 201)
    first = send(reporter_email=email)["work_order_number"]
    newest = send(reporter_email=email.upper())["work_order_number"]
    send(reporter_email=an_address())
    send()
    user = make_user(email=email)
    client = sign_in(user["username"])

    def listed(**params):
        return ok(client.get("/api/complaints/mine", params=params))["service_requests"]

    assert listed() == []
    sql("UPDATE users SET email_verified = TRUE WHERE id = %s", user["id"])
    assert listed() == [
        {"work_order_number": number, "category": "Streetlight", "location": "4 Birch Rd", "status": "open"}
        for number in (newest, first)
    ]
    assert [r["work_order_number"] for r in listed(limit=1)] == [newest]
    sql("UPDATE users SET email = '' WHERE id = %s", user["id"])
    assert listed() == []
