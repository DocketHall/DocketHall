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

"""Applying for a permit: what is refused, what is saved, what it costs and who is told."""

import json

import pytest

from tests.support.accounts import make_user
from tests.support.outbox import mail_settings
from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import attach, make_contractor, set_status, sign_up
from tests.support.questions import agree

URL = "/api/permits"


def choice(admin, *, use=None, **kind):
    """A new permit type and use. Returns the fields that choose them."""
    tag = uid()
    kind = ok(admin.post(f"{URL}/admin/types", json={"name": f"Type {tag}", **kind}), 201)
    use = ok(admin.post(f"{URL}/admin/uses", json={"permit_type_id": kind["id"], "name": f"Use {tag}", **(use or {})}), 201)
    return {"permit_type_id": kind["id"], "permit_use_id": use["id"]}


def application(chosen, **over):
    return {**chosen, "applicant_name": "Alex Applicant", "property_address": "1 Main St", "accepted_terms": True, **over}


def permits():
    return sql("SELECT count(*) FROM permits")[0]


def refused(client, body, status, words, *path):
    """The application is refused with these words, which may blame a field, and nothing is saved."""
    before = permits()
    res = client.post(URL, json=body)
    detail = [{"loc": ["body", *path], "msg": words, "type": "value_error"}] if path else words
    assert (res.status_code, res.json()["detail"]) == (status, detail)
    assert permits() == before


def rows(query, *params):
    """Every row of the query, each as a list."""
    from app.db import pool

    with pool.connection() as conn:
        return [list(r) for r in conn.execute(query, params).fetchall()]


@pytest.fixture()
def mail(api_client):
    """Outgoing mail is set up and staff are told of new applications. Returns a function that reads what waits to be sent."""
    from app.credentials.crypto import decrypt_secret

    mail_settings()
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('email_routing', TRUE, %s::jsonb) "
        "ON CONFLICT (provider) DO UPDATE SET config = EXCLUDED.config",
        json.dumps({"permits_submitted": {"extra_emails": "desk@example.com"}}))

    def waiting():
        """{address: (subject, body)}"""
        found = rows("SELECT recipient, subject, payload FROM core_outbox WHERE kind = 'email' ORDER BY id")
        return {to: (subject, json.loads(decrypt_secret(payload))["body"]) for to, subject, payload in found}

    return waiting


# ------------------------------------------------------------------ what is refused


def test_visitors_must_sign_in(admin_client, anon_client):
    assert anon_client.post(URL, json=application(choice(admin_client))).status_code == 401
    assert permits() == 0


@pytest.mark.parametrize(("over", "words", "field"), [
    ({"accepted_terms": False}, "You must accept the application terms", "accepted_terms"),
    ({"applicant_name": "  "}, "Field required", "applicant_name"),
    ({"accepted_terms": False, "applicant_name": "", "permit_type_id": 999999}, "You must accept the application terms", "accepted_terms"),
])
def test_an_application_without_the_terms_or_a_name_says_what_is_missing(admin_client, applicant_client, over, words, field):
    refused(applicant_client, {**application(choice(admin_client)), **over}, 400, words, field)


@pytest.mark.parametrize(("over", "detail"), [
    ({"permit_type_id": 999999}, "Selected permit type not found"),
    ({"permit_use_id": 999999}, "Selected permit use not found"),
    ({"contractor_id": 999999}, "Selected contractor registration not found"),
    ({"prerequisite_permit_id": 999999}, "Linked permit not found"),
    ({"related_permit_id": 999999}, "Linked permit not found"),
])
def test_an_application_with_a_wrong_or_missing_part_is_refused(admin_client, applicant_client, over, detail):
    refused(applicant_client, {**application(choice(admin_client)), **over}, 400, detail)


@pytest.mark.parametrize(("table", "column", "what"), [("permit_types", "permit_type_id", "type"), ("permit_uses", "permit_use_id", "use")])
def test_a_retired_type_or_use_is_refused(admin_client, applicant_client, table, column, what):
    chosen = choice(admin_client)
    sql(f"UPDATE {table} SET is_active = FALSE WHERE id = %s", chosen[column])
    for draft in (False, True):
        refused(applicant_client, application(chosen, save_as_draft=draft), 400, f"Selected permit {what} not found")


def test_a_use_of_another_type_is_refused(admin_client, applicant_client):
    mixed = {**choice(admin_client), "permit_use_id": choice(admin_client)["permit_use_id"]}
    refused(applicant_client, application(mixed), 400, "Selected permit use not found")


@pytest.mark.parametrize("draft", [False, True])
def test_a_permit_that_comes_with_a_purchase_is_refused(admin_client, applicant_client, monkeypatch, draft):
    chosen = choice(admin_client)
    monkeypatch.setattr("app.modules.permits.status.sold_permits.permit_types_sold_by_modules", lambda conn: {chosen["permit_type_id"]})
    refused(applicant_client, application(chosen, save_as_draft=draft), 409,
            "This permit comes with a reservation. Reserve under Reservations & Rentals to get it.")


def test_the_fields_a_type_requires_are_checked(admin_client, applicant_client):
    chosen = choice(admin_client, name="Fence", required_fields=["parcel_id", "owner_name"])
    refused(applicant_client, application(chosen), 400, "Parcel Number is required for Fence", "parcel_id")
    refused(applicant_client, application(chosen, parcel_id="P-1", owner_name=" "), 400, "Owner Name is required for Fence", "owner_name")
    ok(applicant_client.post(URL, json=application(chosen, parcel_id="P-1", owner_name="Pat", property_address="")), 201)


@pytest.mark.parametrize(("kind", "bad", "good", "problem"), [
    ("text", [None, "", "  "], "Oak", "is required"),
    ("yes_no_explain", [None, "yes", {"answer": "yes"}, {"answer": "maybe", "explanation": "x"}],
     {"answer": "No", "explanation": "None needed"}, "requires a Yes/No selection and explanation"),
    ("impervious_table", [None, {}, {"Garage": {"existing": " "}}, {"Garage": "200"}],
     {"Garage": {"proposed": "200"}}, "requires at least one entry"),
])
def test_the_questions_a_type_requires_are_checked(admin_client, applicant_client, kind, bad, good, problem):
    chosen = choice(admin_client, name="Fence", custom_fields=[
        {"key": "q", "label": "Question", "type": kind, "required": True}, {"key": "extra", "label": "Extra", "type": kind}])
    for answer in bad:
        refused(applicant_client, application(chosen, custom_data={"q": answer}), 400, f"'Question' {problem} for Fence", "custom_data", "q")
    assert ok(applicant_client.post(URL, json=application(chosen, custom_data={"q": good})), 201)["custom_data"] == {"q": good}


def test_questions_about_the_applicant_are_checked_even_when_optional(admin_client, applicant_client):
    chosen = choice(admin_client, name="Fence", custom_fields=[{"key": "cell", "label": "Cell", "type": "phone"}])
    res = applicant_client.post(URL, json=application(chosen, custom_data={"cell": "call me"}))
    assert (res.status_code, res.json()["detail"][0]["loc"]) == (400, ["body", "custom_data", "cell"])
    for cell in ("555-010-0199", ""):
        assert ok(applicant_client.post(URL, json=application(chosen, custom_data={"cell": cell})), 201)["custom_data"] == {"cell": cell}


def test_applicants_cannot_name_another_persons_permit(admin_client, applicant_client, api_app):
    theirs = make_permit(admin_client, sign_up(api_app))["id"]
    chosen = choice(admin_client)
    for field in ("prerequisite_permit_id", "related_permit_id"):
        for draft in (False, True):
            refused(applicant_client, application(chosen, save_as_draft=draft, **{field: theirs}), 403,
                    "Cannot link to another applicant's permit")
        ok(admin_client.post(URL, json=application(chosen, **{field: theirs})), 201)


def test_finished_permits_do_not_count_towards_the_limit_but_drafts_do(admin_client, applicant_client, monkeypatch):
    monkeypatch.setattr("app.modules.permits.applications.applying._MAX_ACTIVE_PERMITS_PER_USER", 2)
    chosen = choice(admin_client)
    old, _ = (ok(applicant_client.post(URL, json=application(chosen, save_as_draft=draft)), 201) for draft in (False, True))
    for status in ("closed", "withdrawn", "expired", "denied", "revoked", "cancelled"):
        refused(applicant_client, application(chosen, save_as_draft=status == "denied"), 429, "Maximum number of active permits reached (2)")
        sql("UPDATE permits SET status = %s WHERE id = %s", status, old["id"])
        old = ok(applicant_client.post(URL, json=application(chosen)), 201)


def test_the_limit_on_drafts_is_named_first(admin_client, applicant_client, monkeypatch):
    for name in ("_MAX_DRAFTS_PER_USER", "_MAX_ACTIVE_PERMITS_PER_USER"):
        monkeypatch.setattr(f"app.modules.permits.applications.applying.{name}", 0)
    chosen = {"permit_type_id": 999999, "permit_use_id": 999999}
    refused(applicant_client, application(chosen, save_as_draft=True), 429, "Maximum number of draft permits reached (0)")
    refused(applicant_client, application(chosen), 429, "Maximum number of active permits reached (0)")


# ------------------------------------------------------------------ what is saved


def test_an_application_is_saved_as_typed_without_spaces_around_it(admin_client, applicant_client):
    typed = {
        "applicant_name": "Alex", "applicant_email": "alex@example.com", "applicant_phone": "555-0100", "property_address": "1 Main St",
        "building_name": "Annex", "suite_name": "2", "parcel_id": "P-1", "owner_name": "Pat", "contractor_name": "Acme",
        "contractor_license": "L-1", "project_description": "A deck", "estimated_value": "5000", "project_name": "Yard",
    }
    chosen = choice(admin_client, kind="annual_license")
    made = ok(applicant_client.post(URL, json=application(chosen, **{k: f"  {v} " for k, v in typed.items()}, custom_data={" ": 1, "a": [2]})), 201)
    assert {k: made[k] for k in typed} == typed | {"estimated_value": "$5,000.00"}
    year, number = made["permit_number"].removeprefix("PRM-").split("-")
    assert len(year) == 4 and int(number) == made["id"]
    assert (made["status"], made["permit_kind"], made["custom_data"]) == ("submitted", "annual_license", {"a": [2]})
    me = applicant_client.get("/api/me").json()["username"]
    assert sql("SELECT applicant_username, accepted_terms, applicant_email_set_by FROM permits WHERE id = %s", made["id"]) == (me, True, "")
    assert rows("SELECT action, actor_username, note FROM permit_activity_log WHERE permit_id = %s", made["id"]) == [
        ["Submitted", me, f"{made['permit_type_name']} — {made['permit_use_name']}"]]


@pytest.mark.parametrize(("typed", "set_by"), [("pat@example.com", "admin"), ("", "")])
def test_an_address_staff_enter_is_marked_as_theirs(admin_client, typed, set_by):
    made = ok(admin_client.post(URL, json=application(choice(admin_client), applicant_email=typed)), 201)
    assert sql("SELECT applicant_email_set_by FROM permits WHERE id = %s", made["id"]) == (set_by,)


def test_an_address_staff_enter_gives_only_a_counter_application_to_its_owner(admin_client, applicant_client, api_app):
    neighbor = sign_up(api_app)
    theirs = ok(applicant_client.post(URL, json=application(choice(admin_client))), 201)["id"]
    counter = ok(admin_client.post(URL, json=application(choice(admin_client))), 201)["id"]
    for permit in (theirs, counter):
        ok(admin_client.patch(f"{URL}/{permit}", json={"applicant_email": neighbor.user["email"]}))
    assert [neighbor.get(f"{URL}/{permit}").status_code for permit in (theirs, counter)] == [403, 200]
    ok(applicant_client.get(f"{URL}/{theirs}"))


def test_only_an_address_that_staff_change_counts_as_theirs(admin_client, applicant_client):
    mine = ok(applicant_client.post(URL, json=application(choice(admin_client))), 201)

    def entered_by():
        return sql("SELECT applicant_email_set_by FROM permits WHERE id = %s", mine["id"])[0]

    before = entered_by()
    for change in ({"review_notes": "Seen"}, {"applicant_email": mine["applicant_email"]}):
        ok(admin_client.patch(f"{URL}/{mine['id']}", json=change))
        assert entered_by() == before == ""
    ok(admin_client.patch(f"{URL}/{mine['id']}", json={"applicant_email": "other@example.com"}))
    assert entered_by() == "admin"


def test_a_draft_may_be_incomplete_and_starts_nothing(admin_client, applicant_client, mail):
    chosen = choice(admin_client, required_fields=["parcel_id"], pricing_mode="fixed_instant", base_fee_cents=5000,
                    custom_fields=[{"key": "q", "label": "Q", "required": True}])
    made = ok(applicant_client.post(URL, json={**chosen, "save_as_draft": True, "custom_data": {"other": "kept"}}), 201)
    assert (made["status"], made["custom_data"]) == ("draft", {"other": "kept"})
    assert rows("SELECT action FROM permit_activity_log WHERE permit_id = %s", made["id"]) == [["Draft Saved"]]
    for table in ("permit_workflow_steps", "permit_fee_entries"):
        assert sql(f"SELECT count(*) FROM {table}") == (0,)
    assert mail() == {}


def test_a_registered_contractor_supplies_the_name_and_license(admin_client, applicant_client):
    contractor = make_contractor(admin_client, license_number="LIC-7", business_name="Acme")
    chosen = choice(admin_client)
    for named in ({"contractor_id": contractor["id"], "contractor_name": "Other"}, {"contractor_license": "lic-7"}):
        made = ok(applicant_client.post(URL, json=application(chosen, **named)), 201)
        assert (made["contractor_id"], made["contractor_name"], made["contractor_license"]) == (contractor["id"], "Acme", "LIC-7")


@pytest.mark.parametrize("expires", ["2020-01-01", "2099-01-01"])
def test_an_expired_contractor_is_noted_for_reviewers(admin_client, applicant_client, expires):
    contractor = make_contractor(admin_client)
    sql("UPDATE contractor_licenses SET license_expires_at = %s WHERE id = %s", expires, contractor["id"])  # it ran out later
    made = ok(applicant_client.post(URL, json=application(choice(admin_client), contractor_id=contractor["id"])), 201)
    noted = rows("SELECT note FROM permit_activity_log WHERE permit_id = %s AND action = 'Contractor Compliance Warning'", made["id"])
    assert noted == ([["License expired on 1 Jan 2020"]] if expires == "2020-01-01" else [])


def test_linked_permits_are_joined_and_give_the_project_its_name(admin_client, applicant_client):
    first, second = (make_permit(admin_client, applicant_client, project_name=name)["id"] for name in ("Yard", "Garage"))
    chosen = choice(admin_client)

    def links(**over):
        made = ok(applicant_client.post(URL, json=application(chosen, **over)), 201)
        return made["project_name"], rows(
            "SELECT source_permit_id, link_type FROM permit_links WHERE target_permit_id = %s ORDER BY id", made["id"])

    both = {"prerequisite_permit_id": first, "related_permit_id": second}
    assert links(**both) == ("Yard", [[first, "enables"], [second, "related"]])
    assert links(**both, project_name="Deck") == ("Deck", [[first, "enables"], [second, "related"]])
    assert links(prerequisite_permit_id=first, related_permit_id=first) == ("Yard", [[first, "enables"]])
    assert links(related_permit_id=second) == ("Garage", [[second, "related"]])
    assert links() == ("", [])


# ------------------------------------------------------------------ what it costs


@pytest.mark.parametrize(("kind", "use", "entries", "fee"), [
    ({"pricing_mode": "fixed_instant", "base_fee_cents": 5000, "state_surcharge_cents": 125}, {},
     [["base_permit", 5000], ["state_surcharge", 125]], "$51.25"),
    ({"pricing_mode": "base_plus_review", "base_fee_cents": 5000}, {"fee_amount": "$9.00"}, [["base_permit", 5000]], "$50.00"),
    ({"pricing_mode": "fixed_instant", "base_fee_cents": 5000}, {"upfront_fee_cents": 700}, [["base_permit", 700]], "$7.00"),
    ({"pricing_mode": "quote_required", "base_fee_cents": 5000}, {"upfront_fee_cents": 700}, [["base_permit", 700]], "$7.00"),
    ({"pricing_mode": "fixed_instant", "base_fee_cents": 5000, "state_surcharge_cents": 125}, {"upfront_fee_cents": 0}, [], "$0.00"),
    ({"pricing_mode": "quote_required", "base_fee_cents": 5000}, {"fee_amount": "$80.00"}, [], "$80.00"),
    ({"pricing_mode": "fixed_instant"}, {"fee_note": "$150 + $100/hr"}, [], ""),
])
def test_what_an_application_costs(admin_client, applicant_client, kind, use, entries, fee):
    made = ok(applicant_client.post(URL, json=application(choice(admin_client, use=use, **kind))), 201)
    assert rows("SELECT category, amount_cents FROM permit_fee_entries WHERE permit_id = %s AND status = 'unpaid' ORDER BY id", made["id"]) == entries
    assert (made["fee_amount"], made["payment_status"]) == (fee, "unpaid")


def test_escrow_is_asked_for_when_applying(admin_client, applicant_client):
    made = ok(applicant_client.post(URL, json=application(choice(admin_client, use={"escrow_cents": 90000}))), 201)
    assert sql("SELECT escrow_required_cents FROM permits WHERE id = %s", made["id"]) == (90000,)
    assert made["fee_summary"]["escrow_due_cents"] == 90000
    deposit = {"entry_type": "escrow_deposit", "description": "Check", "amount_dollars": 500}
    after = ok(agree(admin_client, "POST", f"{URL}/{made['id']}/fees", json=deposit), 201)
    assert after["fee_summary"]["escrow_due_cents"] == 40000


def test_the_catalog_has_standard_wording_when_none_is_saved(admin_client):
    sql("DELETE FROM permit_portal_settings")
    settings = ok(admin_client.get(f"{URL}/admin/catalog"))["settings"]
    assert settings["payment_instructions"].startswith("Payment may be made online")
    assert settings["valuation_brackets"]


# ------------------------------------------------------------------ who is told


def test_the_applicant_staff_and_first_reviewer_are_told(admin_client, api_app, mail):
    reviewer = sign_up(api_app, "admin_staff", title="Planner").user
    applicant = sign_up(api_app)
    chosen = choice(admin_client, use={"upfront_fee_cents": 700, "escrow_cents": 90000, "requires_plans": True},
                    workflow_template=[{"step_name": "Check", "department": "", "assigned_to": reviewer["username"]}])
    sql("DELETE FROM core_outbox")  # the mail about the new accounts
    made = ok(applicant.post(URL, json=application(chosen, applicant_email="typed@example.com")), 201)
    sent = mail()
    number, what = made["permit_number"], f"{made['permit_type_name']} — {made['permit_use_name']}"
    assert list(sent) == [reviewer["email"], "desk@example.com", applicant.user["email"]]
    subject, body = sent[reviewer["email"]]
    assert subject == f"[DocketHall] Permit {number} — Review Requested"
    assert f"{applicant.user['username']} sent Permit {number} (1 Main St) to you (Planner) for review." in body
    assert f"Permit {number} ({what}) was submitted by" in body
    subject, body = sent["desk@example.com"]
    assert subject == f"[DocketHall] New Permit Application {number}"
    assert f"Permit {number} ({what}) was submitted by {applicant.user['username']} for 1 Main St." in body
    assert "No documents were attached." in body
    subject, body = sent[applicant.user["email"]]
    assert subject == f"[DocketHall] Permit Application Received: {number}"
    assert f"Your permit application {number} ({what}) for 1 Main St has been received and is waiting for review." in body
    for part in ("Fee Amount: $7.00", "escrow deposit of $900.00", "Still needed: Design Plans."):
        assert part in body
    assert "create an account" not in body


def test_an_application_with_documents_is_one_message_to_each_member_of_staff(admin_client, api_app, mail):
    reviewer, clerk, filing = (sign_up(api_app, "admin_staff").user for _ in range(3))
    sql("UPDATE core_integrations SET config = %s::jsonb WHERE provider = 'email_routing'", json.dumps(dict.fromkeys(
        ("permits_submitted", "permits_documents"), {"user_ids": [reviewer["id"], clerk["id"], filing["id"]]})))
    chosen = choice(admin_client, workflow_template=[{"step_name": "Check", "department": "", "assigned_to": reviewer["username"]}])
    applicant = sign_up(api_app)
    draft = ok(applicant.post(URL, json=application(chosen, save_as_draft=True)), 201)
    sql("DELETE FROM core_outbox")
    for category, name in (("Design Plans", "deck.pdf"), ("Other", "photo.pdf")):
        ok(attach(applicant, draft, category, name), 201)
    assert mail() == {}  # nothing about files before the application they belong to
    ok(applicant.post(f"{URL}/{draft['id']}/submit"))
    staff_mail = rows("SELECT address, subject FROM core_outbox, unnest(string_to_array(recipient, ', ')) AS address "
                      "WHERE kind = 'email' AND address <> %s", applicant.user["email"])
    number = draft["permit_number"]
    new, review = f"[DocketHall] New Permit Application {number}", f"[DocketHall] Permit {number} — Review Requested"
    assert sorted(staff_mail) == sorted([[reviewer["email"], review], [clerk["email"], new], [filing["email"], new]])
    bodies = [body for address, (_, body) in mail().items() if address != applicant.user["email"]]
    assert len(bodies) == 2 and all("Documents:\n- Design Plans: deck.pdf\n- Other: photo.pdf" in body for body in bodies)
    # A file added afterwards is news.
    sql("DELETE FROM core_outbox")
    ok(attach(applicant, draft, "Plans", "revised.pdf"), 201)
    ((told, (subject, body)),) = mail().items()
    assert subject == f"[DocketHall] Permit {number} — Document Uploaded"
    assert "File: revised.pdf, Round 1" in body  # the title is the file's name until somebody gives it another
    assert set(told.split(", ")) == {reviewer["email"], clerk["email"], filing["email"]}


def test_an_unproven_address_gets_no_mail(admin_client, applicant_client, mail):
    ok(applicant_client.post(URL, json=application(choice(admin_client), applicant_email="victim@example.com")), 201)
    assert list(mail()) == ["desk@example.com"]


def test_a_person_at_the_counter_is_told_how_to_follow_the_permit(admin_client, mail):
    ok(admin_client.post(URL, json=application(choice(admin_client), applicant_email="pat@example.com")), 201)
    _, body = mail()["pat@example.com"]
    assert "create an account with this email address and verify it." in body
    assert "Fee Amount" not in body and "Still needed" not in body


@pytest.mark.parametrize("cards", [False, True])
def test_the_payment_page_is_named_unless_cards_are_taken_here(admin_client, mail, cards):
    settings = ok(admin_client.get(f"{URL}/admin/catalog"))["settings"]
    ok(admin_client.put(f"{URL}/admin/settings", json={**settings, "payment_url": "https://pay.example.com/city"}))
    if cards:
        sql("INSERT INTO core_integrations (provider, enabled) VALUES ('stripe', TRUE) ON CONFLICT (provider) DO UPDATE SET enabled = TRUE")
    ok(admin_client.post(URL, json=application(choice(admin_client, use={"fee_amount": "$80.00"}), applicant_email="pat@example.com")), 201)
    _, body = mail()["pat@example.com"]
    assert "Fee Amount: $80.00" in body
    assert ("Pay online: https://pay.example.com/city" in body) is not cards


def test_nothing_is_saved_if_the_mail_cannot_be(admin_client, applicant_client, mail, monkeypatch):
    def cannot_save(*_, **__):
        raise RuntimeError("cannot save the message")

    monkeypatch.setattr("app.messages.webhooks.dispatch_webhook_event", cannot_save)  # after the mail to staff
    chosen = choice(admin_client)
    with pytest.raises(RuntimeError):
        applicant_client.post(URL, json=application(chosen))
    assert permits() == 0 and mail() == {}


# ------------------------------------------------------------------ what a permit and the catalog show


def test_a_retired_type_or_use_leaves_the_catalog(admin_client):
    kept, old_type, old_use = (choice(admin_client) for _ in range(3))
    sql("UPDATE permit_types SET is_active = FALSE WHERE id = %s", old_type["permit_type_id"])
    sql("UPDATE permit_uses SET is_active = FALSE WHERE id = %s", old_use["permit_use_id"])
    catalog = ok(admin_client.get(f"{URL}/catalog"))
    types, uses = ({item["id"] for item in catalog[part]} for part in ("types", "uses"))
    assert kept["permit_type_id"] in types and old_type["permit_type_id"] not in types
    assert kept["permit_use_id"] in uses and old_use["permit_use_id"] not in uses


def test_the_catalog_marks_only_the_types_that_come_with_a_purchase(admin_client, monkeypatch):
    sold, other = (choice(admin_client)["permit_type_id"] for _ in range(2))
    monkeypatch.setattr("app.modules.permits.catalog.reading.permit_types_sold_by_modules", lambda conn: {sold})
    marked = {t["id"]: t["comes_with_purchase"] for t in ok(admin_client.get(f"{URL}/admin/catalog"))["types"]}
    assert (marked[sold], marked[other]) == (True, False)


def test_a_permit_lists_what_it_is_asked_for_and_still_misses(admin_client, applicant_client):
    extras = [{"name": "Site Sketch", "required": False}, {"name": "Owner Letter", "required": True}]
    chosen = choice(admin_client, use={"requires_coi": True, "extra_documents": extras})
    plain = ok(applicant_client.post(URL, json=application(chosen, contractor_name="Elm Builders")), 201)
    assert plain["missing_documents"] == ["Certificate of Insurance", "Owner Letter"]
    assert [item["done"] for item in plain["document_checklist"]] == [False, False, False]

    ok(attach(applicant_client, plain, "Other", checklist_item="Owner Letter"), 201)
    now = ok(applicant_client.get(f"{URL}/{plain['id']}"))
    assert {item["name"]: item["done"] for item in now["document_checklist"]} == {
        "Certificate of Insurance": False, "Site Sketch": False, "Owner Letter": True}
    assert now["missing_documents"] == ["Certificate of Insurance"]

    contractor = make_contractor(admin_client)
    sql("UPDATE contractor_licenses SET coi_object_key = 'insurance/certificate.pdf' WHERE id = %s", contractor["id"])
    insured = ok(applicant_client.post(URL, json=application(chosen, contractor_id=contractor["id"])), 201)
    assert insured["missing_documents"] == ["Owner Letter"]


@pytest.mark.parametrize(("kind", "contractor", "asked"), [
    ("construction", {}, []),
    ("construction", {"contractor_name": " "}, []),
    ("construction", {"contractor_name": "Elm Builders"}, ["Certificate of Insurance"]),
    ("construction", {"contractor_license": "BC-1"}, ["Certificate of Insurance"]),
    ("annual_license", {}, ["Certificate of Insurance"]),
])
def test_an_owner_who_does_the_work_is_not_asked_for_insurance(admin_client, applicant_client, kind, contractor, asked):
    chosen = choice(admin_client, use={"requires_coi": True}, kind=kind)
    permit = ok(applicant_client.post(URL, json=application(chosen, **contractor)), 201)
    assert [item["name"] for item in permit["document_checklist"]] == asked
    assert permit["missing_documents"] == asked
    mine = ok(applicant_client.get(f"{URL}/mine"))
    assert [row["missing_documents"] for row in mine if row["id"] == permit["id"]] == [asked]


def test_a_permit_takes_its_settings_from_its_type(admin_client, applicant_client):
    made = ok(applicant_client.post(URL, json=application(choice(admin_client, requires_as_built=True))), 201)
    assert made["requires_as_built"] is True


def test_only_unfinished_earlier_permits_hold_a_permit_back(admin_client, applicant_client):
    first, done, later, permit = (make_permit(admin_client, applicant_client) for _ in range(4))
    set_status(done, "approved")
    for source, target in ((first, permit), (done, permit), (permit, later)):
        sql("INSERT INTO permit_links (source_permit_id, target_permit_id, link_type) VALUES (%s, %s, 'enables')",
            source["id"], target["id"])
    seen = ok(applicant_client.get(f"{URL}/{permit['id']}"))
    assert [link["permit_id"] for link in seen["unmet_prerequisites"]] == [first["id"]]
    # Their own linked permits are named to them.
    assert {link["permit_number"] for link in seen["linked_permits"]} == {p["permit_number"] for p in (first, done, later)}


# ------------------------------------------------------------------ permits entered at the counter


@pytest.mark.parametrize(("permit_change", "account", "given"), [
    ("", {}, True),
    ("applicant_email_set_by = ''", {}, False),
    ("status = 'draft'", {}, False),
    ("", {"is_active": False}, False),
    ("", {"email_verified": False}, False),
    ("", {"role": "non_admin_staff"}, False),
    ("", {"email": "someone.else@example.com"}, False),
])
def test_a_counter_permit_goes_only_to_the_verified_resident_it_names(admin_client, permit_change, account, given):
    from app.db import pool
    from app.modules.permits.applications.whose_permit import link_counter_applications

    body = application(choice(admin_client), applicant_email="resident@example.com")
    permit = ok(admin_client.post(URL, json=body), 201)
    if permit_change:
        sql(f"UPDATE permits SET {permit_change} WHERE id = %s", permit["id"])
    user = make_user(**{"email": "resident@example.com", "email_verified": True, **account})
    with pool.connection() as conn:
        link_counter_applications(conn, permit_id=permit["id"])
    owner = sql("SELECT applicant_user_id FROM permits WHERE id = %s", permit["id"])[0]
    assert (owner == user["id"]) is given
