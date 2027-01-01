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

"""A personal access token may do what its permissions say, and nothing just because of whose it is.

`route_access.txt` says which routes a token may use; `test_tokens_and_their_owners_records.py` tries them on real records.
"""

from datetime import date, timedelta

import pytest

from tests.support.accounts import browser, make_user, sign_in, token_browser
from tests.support.agendas import finalize, make_agenda
from tests.support.complaints import attach, file_complaint, say
from tests.support.outbox import mail_settings
from tests.support.payments import make_permit, ok, post_bill, sql, uid
from tests.support.questions import agree
from tests.support.website import limit_visitors, picture


@pytest.fixture()
def token(api_client, monkeypatch):
    """A clerk with a confirmed address, and a browser that sends only their token, which may view agendas."""
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    user = make_user("admin_staff", email=f"{uid().lower()}@example.com", email_verified=True, first_name="Dana", last_name="Reed")
    return token_browser(user, "agendas.view"), user


def test_in_person_is_none_for_a_token():
    from app.auth.sessions import in_person

    person = {"id": 1}
    assert in_person(person) is person
    assert in_person(None) is None
    assert in_person({"id": 1, "auth_method": "pat"}) is None


def test_a_verified_owner_is_there_in_person():
    from app.registry.payable import is_verified_owner

    owner = {"email": "Pat@example.com", "email_verified": True}
    assert is_verified_owner(owner, "pat@example.com")
    assert not is_verified_owner({**owner, "auth_method": "pat"}, "pat@example.com")


def test_a_token_does_not_open_its_owners_bill(token, admin_client):
    client, user = token
    bill = post_bill(admin_client, {"payer_name": "Pat", "payer_email": user["email"], "bill_type": "utility", "amount_due": "$10.00",
                                    "description": "Water"})
    url = f"/api/payments/public/bills/{bill['reference_number']}/receipt.pdf"
    assert client.get(url).status_code == 404


def test_a_token_does_not_pay_as_the_applicant(token, admin_client, applicant_client):
    from app.refusals import Refusal

    from app.db import pool
    from app.modules.permits.fees.online_payments import _permit_charge

    permit = make_permit(admin_client, applicant_client)
    owner = sql("SELECT applicant_user_id FROM permits WHERE id = %s", permit["id"])[0]
    with pool.connection() as conn, pytest.raises(Refusal) as refused:
        _permit_charge(conn, permit["id"], "", {"id": owner, "username": "x", "permissions": ["agendas.view"], "auth_method": "pat"}, "")
    assert refused.value.status_code == 401


def test_what_a_token_files_is_not_filed_as_its_owner(token):
    client, user = token
    ok(client.post("/api/complaints/public", json={
        "subject_property_address": "9 Elm St", "conduct_description": "Tall weeds", "complainant_name": "Someone Else",
        "complainant_email": "else@example.com"}))
    assert sql("SELECT complainant_user_id FROM complaints ORDER BY id DESC LIMIT 1") == (None,)


def test_a_token_does_not_comment_on_an_agenda_as_its_owner(token, admin_client):
    client, user = token
    agenda = make_agenda(admin_client, "Paving")
    finalize(admin_client, agenda["id"])
    url = f"/api/agendas/public/{agenda['id']}/comments"
    refused = client.post(url, json={"body": "I am in favor"})
    assert refused.status_code == 401 and "sign in" in refused.json()["detail"]
    assert sql("SELECT count(*) FROM agenda_public_comments") == (0,)
    ok(sign_in(user["username"]).post(url, json={"body": "I am in favor"}), 201)


@pytest.fixture()
def under_a_name(admin_client):
    """Where somebody writes under a name of their own. Nobody else may use that of somebody who works for the city."""
    agenda = make_agenda(admin_client, "Paving")
    finalize(admin_client, agenda["id"])
    category = ok(admin_client.post("/api/blog/categories", json={"name": "News", "comment_policy": "open"}), 201)["id"]
    post = ok(agree(admin_client, "POST", "/api/blog/posts", json={
        "category_id": category, "title": "Parks", "body": "Text", "is_published": True}), 201)["id"]
    return {
        "speaker": lambda client: client.post(
            f"/api/agendas/public/{agenda['id']}/speakers", json={"speaker_name": "Dana Reed", "email": "dana@example.com"}),
        "blog comment": lambda client: client.post(
            f"/api/blog/public/posts/{post}/comments", json={"author_name": "Dana Reed", "body": "Good news"}),
    }


@pytest.mark.parametrize("what", ["speaker", "blog comment"])
def test_a_token_does_not_write_under_its_owners_name(token, under_a_name, what):
    client, user = token
    refused = under_a_name[what](client)
    assert refused.status_code == 400 and "city official or staff member" in refused.text
    ok(under_a_name[what](sign_in(user["username"])), 201)


def test_a_token_does_not_vote_as_its_owner(token, admin_client):
    client, user = token
    poll = ok(agree(admin_client, "POST", "/api/forms", json={
        "title": "Which park?", "form_kind": "poll", "allow_anonymous": False,
        "fields": [{"key": "q", "label": "Which?", "type": "radio", "options": ["North", "South"]}]}), 201)["id"]
    vote = {"json": {"responses": {"q": "North"}}}
    assert client.post(f"/api/forms/public/{poll}/submit", **vote).status_code == 401
    ok(sign_in(user["username"]).post(f"/api/forms/public/{poll}/submit", **vote), 201)


def test_a_token_does_not_use_up_its_owners_like(token, admin_client, monkeypatch):
    client, user = token
    album = ok(admin_client.post("/api/gallery/albums", json={"title": "Parks", "is_public": True, "allow_likes": True}), 201)["id"]
    photo = ok(admin_client.post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"},
                                 files={"file": ("park.png", picture(), "image/png")}), 201)["id"]
    owner = sign_in(user["username"])
    limit_visitors(monkeypatch)
    likes = [ok(each.post(f"/api/gallery/public/photos/{photo}/like"))["likes_count"] for each in (client, owner, owner)]
    assert likes == [1, 2, 2]


def test_a_token_does_not_add_to_the_complaint_its_owner_filed(token):
    client, user = token
    owner = sign_in(user["username"])
    mine = file_complaint(owner)
    assert attach(client, mine).status_code == 403
    ok(attach(owner, mine))


def test_a_token_does_not_vouch_for_its_owners_address(token, monkeypatch):
    """Whoever signed in with an address need not open an emailed link to show that it is theirs."""
    client, user = token
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    mail_settings()

    def status_of_request(sender, days):
        hall = sql("INSERT INTO reservable_facilities (name) VALUES (%s) RETURNING id", f"Hall {uid()}")[0]
        ok(sender.post("/api/calendar/reservations/public", json={
            "facility_id": hall, "event_date": (date.today() + timedelta(days=days)).isoformat(), "requester_name": "Dana",
            "requester_email": user["email"]}), 201)
        return sql("SELECT status FROM facility_reservations WHERE facility_id = %s", hall)[0]

    assert status_of_request(client, 30) == "unconfirmed"
    assert status_of_request(sign_in(user["username"]), 31) == "pending"


def waiting_for(client):
    return {item["title"] for item in ok(client.get("/api/notifications/pending"))["items"]}


def test_a_token_does_not_hear_of_its_owners_permits(token, admin_client, applicant_client):
    user = make_user("non_admin_staff")
    client = token_browser(user, "agendas.view")
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET applicant_user_id = %s, status = 'needs_info' WHERE id = %s", user["id"], permit["id"])
    owners = waiting_for(sign_in(user["username"]))
    assert owners and waiting_for(client) == set()
    assert waiting_for(token_browser(user, "permits.submit")) == owners, "This one may track them"


def test_a_token_does_not_clear_its_owners_list(token):
    client, user = token
    for path, body in (("resolve", {"item_key": "permit-1"}), ("resolve-all", {"item_keys": ["permit-1"]})):
        assert client.post(f"/api/notifications/{path}", json=body).status_code == 403
    assert sql("SELECT count(*) FROM user_notification_resolutions") == (0,)
    ok(sign_in(user["username"]).post("/api/notifications/resolve", json={"item_key": "permit-1"}))


def test_a_token_opens_a_file_of_its_owners_complaint_only_if_it_tracks_them(token):
    client, user = token
    owner = sign_in(user["username"])
    mine = file_complaint(owner)
    ok(attach(owner, mine))
    url = f"/api/complaints/documents/{sql('SELECT id FROM complaint_documents WHERE complaint_id = %s', mine['id'])[0]}/download"
    assert owner.get(url).status_code == 200
    assert browser().get(url).status_code == 403
    assert client.get(url).status_code == 403
    assert token_browser(user, "complaints.submit").get(url).status_code == 200


def test_reading_the_log_book_does_not_show_a_token_what_its_owner_filed(token):
    from app.auth.sessions import in_person
    from app.db import pool
    from app.modules.complaints.listings import case_open_to, cases_open_to

    _, user = token
    mine = file_complaint(sign_in(user["username"]))
    number = sql("SELECT complaint_number FROM complaints WHERE id = %s", mine["id"])[0]

    def seen(*permissions, **how):
        caller = {"id": user["id"], "username": user["username"], "permissions": list(permissions), **how}
        assert (in_person(caller) is None) == bool(how)
        with pool.connection() as conn:
            return [r["id"] for r in cases_open_to(conn, caller, "", "", 10)], case_open_to(conn, caller, number) is not None

    pat = {"auth_method": "pat"}
    assert seen("complaints.log") == ([mine["id"]], True)
    assert seen("complaints.log", **pat) == ([], False)
    assert seen("complaints.log", "complaints.submit", **pat) == ([mine["id"]], True)
    assert seen("complaints.manage", **pat) == ([mine["id"]], True)


def test_a_token_sees_a_confidential_file_by_permission_and_not_because_its_owner_added_it(token):
    _, user = token
    case = file_complaint(sign_in(user["username"]))
    sql("UPDATE complaints SET complainant_user_id = NULL WHERE id = %s", case["id"])
    sql("INSERT INTO complaint_documents (complaint_id, title, filename, content_type, size_bytes, object_key, uploaded_by, is_confidential) "
        "VALUES (%s, 'Photo', 'a.txt', 'text/plain', 1, 'none', %s, TRUE)", case["id"], user["username"])
    seen = {scopes: len(ok(token_browser(user, *scopes).get(f"/api/complaints/{case['id']}"))["documents"])
            for scopes in (("complaints.manage",), ("complaints.manage", "complaints.view_private"))}
    assert list(seen.values()) == [0, 1]
    assert len(ok(sign_in(user["username"]).get(f"/api/complaints/{case['id']}"))["documents"]) == 1


def test_a_token_does_not_use_the_assistant_of_the_website(token):
    client, user = token
    assert client.get("/api/ai/status").status_code == 403
    assert token_browser(user, "permits.manage").get("/api/ai/status").status_code == 403
    assert sign_in(user["username"]).get("/api/ai/status").status_code == 200


def test_a_token_does_not_claim_the_registration_with_its_owners_address(token):
    _, user = token
    registration = sql("INSERT INTO contractor_licenses (license_number, business_name, email) VALUES (%s, 'Reed Roofing', %s) RETURNING id",
                       uid(), user["email"])[0]
    linked = ("SELECT user_id FROM contractor_licenses WHERE id = %s", registration)
    tracker = token_browser(user, "permits.submit")
    assert ok(tracker.get("/api/permits/contractors/mine")) == {"contractor": None}
    assert sql(*linked) == (None,)
    assert ok(sign_in(user["username"]).get("/api/permits/contractors/mine"))["contractor"]["id"] == registration
    assert ok(tracker.get("/api/permits/contractors/mine"))["contractor"]["id"] == registration, "Its owner linked it"


def test_a_token_reads_the_staff_guides_only_for_a_job(token):
    client, user = token

    def audiences(reader):
        return {guide["audience"] for guide in ok(reader.get("/api/docs"))}

    assert "staff" in audiences(sign_in(user["username"]))
    assert audiences(client) <= {"all", "public"}
    assert "staff" in audiences(token_browser(user, "permits.manage"))
    assert "admin" in audiences(token_browser(user, "settings.manage"))


def test_a_token_does_not_confirm_an_address(token):
    client, _ = token
    assert client.post("/api/email-verification/confirm", json={"token": "x"}).status_code == 403


def test_a_token_lists_its_owners_reports_only_if_it_tracks_them(token):
    client, user = token
    mine = file_complaint(sign_in(user["username"]))
    sql("UPDATE complaints SET complainant_name = 'Dana Reed' WHERE id = %s RETURNING id", mine["id"])
    sql("INSERT INTO public_works_orders (work_order_number, category, location, description, reporter_email) "
        "VALUES (%s, 'Pothole', 'Elm St', 'Deep', %s) RETURNING id", uid(), user["email"])

    def listed(reader):
        answer = ok(reader.get("/api/complaints/mine"))
        return len(answer["items"]), len(answer["service_requests"])

    assert client.get("/api/complaints/mine").status_code == 403
    assert listed(token_browser(user, "complaints.manage")) == (0, 0), "Who complained needs complaints.view_private"
    assert listed(token_browser(user, "complaints.submit")) == listed(sign_in(user["username"])) == (1, 1)


def test_a_token_does_not_decide_on_a_drawing_because_its_owner_may(token, admin_client, applicant_client):
    """Of those who manage permits, only the one whose job it is and administrators decide."""
    permit = make_permit(admin_client, applicant_client)
    for decider in (make_user("admin"), make_user("admin_staff", title="City Engineer")):
        client = token_browser(decider, "permits.manage")
        review = {"url": f"/api/permits/{permit['id']}/as-built/review", "json": {"action": "request_revisions", "notes": "Show the culvert."}}
        assert client.post(**review).status_code == 403
        ok(agree(sign_in(decider["username"]), "POST", review["url"], json=review["json"]))


def test_a_token_changes_its_owners_proposals_only_if_it_may_make_them(token):
    _, user = token
    colleague = make_user("council_member")
    owner, paper = sign_in(user["username"]), {"files": {"file": ("map.txt", b"Map")}}

    def made_by(client):
        number = ok(client.post("/api/agendas/council/submissions", json={"title": "Crosswalk"}), 201)["id"]
        url = f"/api/agendas/council/submissions/{number}"
        return url, ok(client.post(f"{url}/documents", **paper), 201)["id"]

    def answers(client, url, file):
        return [res.status_code for res in (
            client.patch(url, json={"title": "Two crosswalks"}), client.post(f"{url}/documents", **paper),
            client.get(f"{url}/documents/{file}/download"), agree(client, "DELETE", f"{url}/documents/{file}"), agree(client, "DELETE", url))]

    sql("UPDATE users SET permissions = '[\"agendas.submit\"]'::jsonb WHERE id = %s RETURNING id", user["id"])
    own, others = made_by(owner), made_by(sign_in(colleague["username"]))
    assert answers(token_browser(user, "agendas.view"), *own) == [403] * 5
    proposer = token_browser(user, "agendas.submit")
    assert answers(proposer, *others) == [403] * 5
    assert answers(proposer, *own) == [200, 201, 200, 200, 200]


def test_a_token_writes_on_its_owners_complaint_only_if_it_tracks_them(token):
    _, user = token
    own, others = file_complaint(sign_in(user["username"])), file_complaint(sign_in(make_user()["username"]))
    assert say(token_browser(user, "complaints.log"), own, "Still there").status_code == 403
    tracker = token_browser(user, "complaints.submit")
    assert say(tracker, others, "Still there").status_code == 403
    ok(say(tracker, own, "Still there"), 201)


def test_a_token_opens_its_owners_permit_only_if_it_tracks_them(admin_client, applicant_client, monkeypatch):
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    user = make_user()
    own, others = make_permit(admin_client, applicant_client), make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET applicant_user_id = %s WHERE id = %s RETURNING id", user["id"], own["id"])
    assert token_browser(user, "agendas.view").get(f"/api/permits/{own['id']}").status_code == 403
    tracker = token_browser(user, "permits.submit")
    assert tracker.get(f"/api/permits/{others['id']}").status_code == 403
    assert tracker.get(f"/api/permits/{own['id']}").status_code == 200
