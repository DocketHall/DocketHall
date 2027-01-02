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

"""Answering a form or poll: what is refused, what is saved and who is told. Limits are in test_form_answer_limits."""

import json
import secrets

import pytest

from app.values.field_errors import CONTACT_NEEDED
from tests.support.days import day
from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql
from tests.support.questions import agree

FIELDS = [
    {"key": "name", "label": "Name", "type": "text"},
    {"key": "story", "label": "Story", "type": "textarea"},
    {"key": "count", "label": "Count", "type": "number"},
    {"key": "day", "label": "Day", "type": "date"},
    {"key": "color", "label": "Color", "type": "select", "options": ["Red", "Blue"]},
    {"key": "park", "label": "Park", "type": "radio", "options": ["North", "South"]},
    {"key": "before", "label": "Before", "type": "yes_no_explain"},
    {"key": "surfaces", "label": "Surfaces", "type": "impervious_table", "rows": ["Garage"]},
]
ANSWERS = {
    "name": "Pat", "story": "Long\nago", "count": 3, "day": "2030-01-02", "color": "Red", "park": "South",
    "before": {"answer": "yes", "explanation": "Twice"}, "surfaces": {"Garage": {"existing": "200"}},
}


def make_form(admin, *fields, **over):
    return ok(agree(admin, "POST", "/api/forms", json={"title": "Survey", "fields": list(fields) or [{"label": "Note"}], **over}), 201)["id"]


def answer(client, form, answers=None, **sender):
    return client.post(f"/api/forms/public/{form}/submit", json={"responses": answers or {}, **sender})


def saved():
    from app.db import pool

    with pool.connection() as conn:
        return [r["responses"] for r in conn.execute("SELECT responses FROM city_form_submissions ORDER BY id").fetchall()]


def refused(client, form, answers, message, *fields, **sender):
    """Refused with this message at these fields, and nothing is saved."""
    before = saved()
    res = answer(client, form, answers, **sender)
    problems = res.json()["detail"]
    assert (res.status_code, problems[0]["msg"]) == (400, message)
    assert [p["loc"] for p in problems] == [["body", *field] for field in fields]
    assert saved() == before


@pytest.fixture()
def mail(api_client, monkeypatch):
    """Outgoing mail is set up and staff are told of new answers. Returns a function that reads what waits to be sent."""
    from app.credentials.crypto import decrypt_secret
    from app.db import pool

    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    mail_settings()
    # Staff are told once in five minutes for each form number, and an earlier test may have used the same one.
    sql("SELECT setval('city_forms_id_seq', %s)", secrets.randbelow(10**9) + 10**6)
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('email_routing', TRUE, %s::jsonb) "
        "ON CONFLICT (provider) DO UPDATE SET config = EXCLUDED.config",
        json.dumps({"forms_submitted": {"extra_emails": "desk@example.com"}}))

    def waiting():
        """[(addresses, subject, body)]"""
        with pool.connection() as conn:
            found = conn.execute("SELECT recipient, subject, payload FROM core_outbox ORDER BY id").fetchall()
        return [(r["recipient"], r["subject"], json.loads(decrypt_secret(r["payload"]))["body"]) for r in found]

    return waiting


# ------------------------------------------------------------------ what is saved


def test_every_kind_of_question_can_be_answered(admin_client, anon_client):
    form = make_form(admin_client, *[{**f, "required": True} for f in FIELDS])
    made = ok(answer(anon_client, form, {**ANSWERS, "unknown": "dropped"}, submitter_name=" Pat ", submitter_email="pat@example.com"), 201)
    assert set(made) == {"id", "form_id", "created_at", "poll_results"}
    assert (made["form_id"], made["poll_results"]) == (form, None)
    assert saved() == [ANSWERS]
    assert sql("SELECT submitter_name, submitter_email, status, voter_user_key, voter_email_key FROM city_form_submissions") == (
        "Pat", "pat@example.com", "new", "", "")


def test_questions_that_are_not_required_can_be_left_out(admin_client, anon_client):
    form = make_form(admin_client, *FIELDS)
    blank = {key: None for key in ANSWERS}
    for answers in ({}, blank, {"color": "", "park": " "}):
        ok(answer(anon_client, form, answers), 201)
    assert saved() == [{}, blank, {"color": "", "park": " "}]


def test_staff_read_the_answers_in_the_pdf_and_spreadsheet(admin_client, anon_client):
    from tests.support.permits import pdf_text

    form = make_form(admin_client, *FIELDS)
    made = ok(answer(anon_client, form, ANSWERS, submitter_name="Pat"), 201)
    header, *lines = admin_client.get(f"/api/forms/{form}/submissions.csv").content.decode("utf-8-sig").splitlines()
    assert header == "ID,Submitted,Name,Email,Phone,Status,Name,Story,Count,Day,Color,Park,Before,Surfaces,Staff Notes"
    assert "yes: Twice" in lines[-1] and '{""Garage"": {""existing"": ""200""}}' in lines[-1]
    text = pdf_text(admin_client.get(f"/api/forms/submissions/{made['id']}/pdf").content)
    for part in ("Survey", f"Submission#{made['id']}", "Pat", "YES—Twice", "Garage"):
        assert part in text


def test_the_pdf_keeps_zeros_and_line_breaks_and_gives_the_time_in_the_city(admin_client, anon_client):
    import io

    from pypdf import PdfReader

    ok(admin_client.put("/api/branding", json={"city_timezone": "America/Chicago"}))
    form = make_form(admin_client, *FIELDS)
    made = ok(answer(anon_client, form, {"count": 0, "story": "Long\nago", "name": ""}), 201)
    sql("UPDATE city_form_submissions SET created_at = '2026-02-11T03:05:00+00:00'")
    pages = PdfReader(io.BytesIO(admin_client.get(f"/api/forms/submissions/{made['id']}/pdf").content)).pages
    text = "\n".join(page.extract_text() for page in pages)
    assert "Submitted 10 Feb 2026, 9:05 PM" in text
    assert "Count 0" in text and "Name No answer" in text
    assert "Long\nago" in text


# ------------------------------------------------------------------ what is refused


@pytest.mark.parametrize(("key", "bad"), [
    *[(key, value) for key in ("name", "story", "count", "day", "color", "park") for value in ({"a": 1}, ["a"])],
    ("before", "yes"), ("before", ["yes"]), ("surfaces", "200"),
])
def test_an_answer_of_the_wrong_kind_is_refused(admin_client, anon_client, key, bad):
    form = make_form(admin_client, *FIELDS)
    label = next(f["label"] for f in FIELDS if f["key"] == key)
    refused(anon_client, form, {**ANSWERS, key: bad}, f"Invalid value type for '{label}'", ["responses", key])


def test_only_the_listed_choices_are_taken(admin_client, anon_client):
    # A choice without options can no longer be published, but forms saved before that still take any answer.
    form = make_form(admin_client, *FIELDS, {"key": "open", "label": "Open", "type": "select"}, is_public=False)
    sql("UPDATE city_forms SET is_public = TRUE WHERE id = %s", form)
    for key, label in (("color", "Color"), ("park", "Park")):
        refused(anon_client, form, {key: "Green"}, f"Invalid option for '{label}'", ["responses", key])
    ok(answer(anon_client, form, {"color": " Red ", "open": "Anything"}), 201)


@pytest.mark.parametrize(("kind", "blank"), [
    *[(kind, value) for kind in ("text", "textarea", "number", "date", "select", "radio", "impervious_table") for value in (None, "")
      if (kind, value) != ("impervious_table", "")],
    ("text", "  "), ("impervious_table", {}),
    *[("yes_no_explain", value) for value in (
        None, {}, {"answer": "yes"}, {"answer": "yes", "explanation": " "}, {"answer": "maybe", "explanation": "Why"})],
])
def test_a_required_question_must_be_answered(admin_client, anon_client, kind, blank):
    form = make_form(admin_client, {"key": "q", "label": "Question", "type": kind, "required": True, "options": ["A"]})
    message = "'Question' requires Yes/No and explanation" if kind == "yes_no_explain" else "'Question' is required"
    refused(anon_client, form, {"q": blank}, message, ["responses", "q"])
    refused(anon_client, form, {}, message, ["responses", "q"])


def test_a_form_that_is_not_anonymous_needs_a_name_and_a_way_to_reply(admin_client, anon_client, applicant_client):
    form = make_form(admin_client, allow_anonymous=False)
    for client in (anon_client, applicant_client):
        refused(client, form, {}, "Field required", ["submitter_name"], submitter_name=" ", submitter_email="pat@example.com")
        refused(client, form, {}, CONTACT_NEEDED, ["submitter_email"], ["submitter_phone"], submitter_name="Pat", submitter_phone=" ")
    ok(answer(anon_client, form, submitter_name="Pat", submitter_email="pat@example.com"), 201)
    ok(answer(anon_client, form, submitter_name="Pat", submitter_phone=" 651-555-0142 "), 201)
    assert sql("SELECT submitter_email, submitter_phone FROM city_form_submissions ORDER BY id DESC LIMIT 1") == ("", "651-555-0142")
    assert answer(anon_client, form, submitter_name="Pat", submitter_phone="call me").status_code == 422


def test_staff_see_the_phone_number_wherever_they_read_an_answer(admin_client, anon_client, mail):
    from tests.support.permits import pdf_text

    form = make_form(admin_client, forward_emails="clerk@example.com")
    made = ok(answer(anon_client, form, submitter_name="Pat", submitter_phone="651-555-0142"), 201)
    assert ok(admin_client.get(f"/api/forms/{form}/submissions"))[0]["submitter_phone"] == "651-555-0142"
    assert "Pat,,651-555-0142,New" in admin_client.get(f"/api/forms/{form}/submissions.csv").text
    assert "651-555-0142" in pdf_text(admin_client.get(f"/api/forms/submissions/{made['id']}/pdf").content)
    assert ["Submitted By: Pat (651-555-0142)" in body for to, _, body in mail() if to == "clerk@example.com"] == [True]


@pytest.mark.parametrize("over", [{"is_public": False}, {"closes_at": "2020-01-01"}, None])
def test_a_closed_hidden_or_unknown_form_takes_no_answers(admin_client, anon_client, over):
    form = make_form(admin_client, **over) if over else 999999
    for client in (anon_client, admin_client):
        res = answer(client, form)
        assert (res.status_code, res.json()["detail"]) == (404, "Form or poll not found or closed")
    assert saved() == []


def test_the_order_in_which_problems_are_named(admin_client, anon_client):
    """The sender, then the size, then the kinds of answer, then what is missing, then room on the form.

    Room comes last, so that a forgotten question does not use up what a visitor may still send to a full form.
    """
    sql("INSERT INTO city_form_submissions (form_id) SELECT %s FROM generate_series(1, 10000)",
        form := make_form(admin_client, *FIELDS[:1], {"key": "must", "label": "Must", "required": True}, allow_anonymous=False))
    sender = {"submitter_name": "Pat", "submitter_email": "pat@example.com"}
    huge = {"name": ["x" * 66_000]}
    assert answer(anon_client, form, huge).status_code == 400
    assert answer(anon_client, form, huge, **sender).status_code == 413
    refused(anon_client, form, {"name": ["x"]}, "Invalid value type for 'Name'", ["responses", "name"], **sender)
    assert answer(anon_client, form, {}, **sender).status_code == 400
    res = answer(anon_client, form, {"must": "x"}, **sender)
    assert (res.status_code, res.json()["detail"]) == (429, "Submission limit reached for this form")


CONTACT = [{"key": k, "label": k.title(), "type": k} for k in ("name", "email", "phone", "address")]


def test_questions_about_the_sender_are_checked(admin_client, anon_client):
    form = make_form(admin_client, *CONTACT)
    given = {"name": "Pat", "email": "pat@example.com", "phone": "555-010-0199 x4", "address": "1 Oak St, Unit 2"}
    for answers in (given, {k: "" for k in given}, {k: None for k in given}):
        ok(answer(anon_client, form, answers), 201)
        assert saved()[-1] == answers
    for key, bad, message in (
        ("email", "pat", "Please enter a valid email address"),
        ("phone", "call me", "Enter a phone number, such as 651-555-0100, or leave it empty"),
        ("name", "x" * 161, "Use 160 characters or fewer"),
        ("address", "x" * 301, "Use 300 characters or fewer"),
        ("phone", 5550100, "This value is not valid"),
        ("name", {"a": 1}, "Invalid value type for 'Name'"),
    ):
        refused(anon_client, form, {**given, key: bad}, message, ["responses", key])


STAY = [{"key": "from", "label": "Leaving", "type": "date"}, {"key": "to", "label": "Back", "type": "date", "not_before": "from"}]


def test_a_date_can_be_held_to_an_earlier_one(admin_client, anon_client):
    form = make_form(admin_client, *STAY)
    # The public form is told the rule, to show it before anything is sent.
    listed = next(f for f in ok(anon_client.get("/api/forms/public")) if f["id"] == form)
    assert {f["key"]: f.get("not_before") for f in listed["fields"]} == {"from": None, "to": "from"}
    refused(anon_client, form, {"from": "2030-06-10", "to": "2030-06-09"}, "'Back' cannot be before 'Leaving'", ["responses", "to"])
    refused(anon_client, form, {"from": "2030-06-10", "to": "June"}, "Enter a valid date", ["responses", "to"])
    for to in ("2030-06-10", "2030-07-01", "", None):
        ok(answer(anon_client, form, {"from": "2030-06-10", "to": to}), 201)
    ok(answer(anon_client, form, {"to": "2030-06-01"}), 201)


def test_dates_without_a_rule_are_not_compared(admin_client, anon_client):
    form = make_form(admin_client, *[{**f, "not_before": ""} for f in STAY])
    ok(answer(anon_client, form, {"from": "2030-06-10", "to": "2030-06-09"}), 201)


# ------------------------------------------------------------------ polls


CHOICE = {"key": "q", "label": "Which park?", "type": "radio", "options": ["North", "South"]}


def test_poll_results_are_shown_only_when_the_city_wants_that(admin_client, anon_client):
    shown, hidden = (make_form(admin_client, CHOICE, form_kind="poll", show_poll_results=show) for show in (True, False))
    results = ok(answer(anon_client, shown, {"q": "North"}), 201)["poll_results"]
    assert results == {"total_votes": 1, "tallies": {"q": {"North": 1, "South": 0}}, "labels": {"q": "Which park?"}}
    assert ok(answer(anon_client, hidden, {"q": "North"}), 201)["poll_results"] is None
    listed = {f["id"]: f["poll_results"] for f in ok(anon_client.get("/api/forms/public"))}
    assert (listed[shown], listed[hidden]) == (results, None)
    staff = {f["id"]: (f["submission_count"], f["poll_results"]["total_votes"]) for f in ok(admin_client.get("/api/forms")) if f["form_kind"] == "poll"}
    assert staff == {shown: (1, 1), hidden: (1, 1)}


def test_who_voted_is_not_kept_beside_the_answers(admin_client, applicant_client):
    ok(answer(applicant_client, make_form(admin_client, CHOICE, form_kind="poll"), {"q": "North"}), 201)
    account, address = sql("SELECT voter_user_key, voter_email_key FROM city_form_submissions")
    assert len(account) == 64 and address == ""  # the address is not verified


def test_an_unverified_voter_is_let_in_when_the_city_cannot_send_mail(admin_client, applicant_client):
    form = make_form(admin_client, CHOICE, form_kind="poll", allow_anonymous=False)
    ok(answer(applicant_client, form, {"q": "North"}), 201)


def test_the_demo_site_lets_people_vote_again(admin_client, applicant_client, monkeypatch):
    form = make_form(admin_client, CHOICE, form_kind="poll", allow_anonymous=False)
    monkeypatch.setenv("DEMO_MODE", "true")
    for _ in range(2):
        ok(answer(applicant_client, form, {"q": "North"}), 201)


# ------------------------------------------------------------------ who is told


def test_staff_the_city_and_the_sender_are_told(admin_client, anon_client, mail):
    form = make_form(admin_client, *FIELDS, forward_emails="a@example.com, b@example.com")
    number = ok(answer(anon_client, form, ANSWERS, submitter_name="Pat", submitter_email="pat@example.com"), 201)["id"]
    staff, city, sender = mail()
    assert staff[:2] == ("desk@example.com", "[DocketHall] New Submission: Survey")
    assert "A new response was submitted for 'Survey' by Pat." in staff[2]
    for text in (staff[2], city[2]):
        assert f"https://city.example/app#forms-manage/{form}/submissions" in text
    assert f"https://city.example/#forms/{form}" in sender[2]
    assert city[:2] == ("a@example.com, b@example.com", f"[DocketHall] Form Submission: Survey (#{number})")
    assert "\n".join([
        "Form: Survey", f"Submission ID: #{number}", "Submitted By: Pat (pat@example.com)", "", "Responses:",
        "- Name: Pat", "- Story: Long\nago", "- Count: 3", "- Day: 2030-01-02", "- Color: Red", "- Park: South",
        "- Before: yes: Twice", '- Surfaces: {"Garage": {"existing": "200"}}',
    ]) in city[2]
    assert sender[:2] == ("pat@example.com", "[DocketHall] Confirmation: Survey")
    assert f"Your confirmation ID is #{number}." in sender[2]


def test_an_unnamed_sender_is_called_anonymous_and_gets_no_mail(admin_client, anon_client, mail):
    form = make_form(admin_client, FIELDS[0], FIELDS[6], forward_emails="a@example.com")
    ok(answer(anon_client, form), 201)
    staff, city = mail()
    assert "by Anonymous." in staff[2]
    assert "Submitted By: Anonymous\n" in city[2] and "- Name: \n- Before: " in city[2]


def test_no_answer_is_kept_if_its_mail_cannot_be_saved(admin_client, anon_client, mail, monkeypatch):
    from app.messages import mail as city_mail

    def cannot_save(*_, **__):
        raise RuntimeError("cannot save the message")

    monkeypatch.setattr(city_mail, "send_direct_email", cannot_save)  # after the mail to staff
    form = make_form(admin_client, forward_emails="a@example.com")
    with pytest.raises(RuntimeError):
        answer(anon_client, form)
    assert saved() == [] and mail() == []


# ------------------------------------------------------------------ what staff set up


def test_questions_are_tidied_when_a_form_is_saved(admin_client):
    made = ok(agree(admin_client, "POST", "/api/forms", json={"title": " Survey ", "is_public": False, "fields": [
        {"label": " First Name "}, {"key": "First-Name", "label": "Again", "type": "magic"}, {"label": ""},
        {"key": "first_name", "label": "Third", "type": "select", "options": " A \n\nB", "required": 1, "section": " S ", "help_text": " H "},
        {"key": "--", "label": "??", "type": "impervious_table", "rows": [" Roof ", ""]},
        {"key": "none", "label": "None", "type": "radio", "options": 5},
    ]}), 201)
    base = {"section": "", "type": "text", "required": False, "help_text": ""}
    assert made["title"] == "Survey"
    assert made["fields"] == [
        {**base, "key": "first_name", "label": "First Name"},
        {**base, "key": "first_name_2", "label": "Again"},
        {"key": "first_name_4", "label": "Third", "type": "select", "options": ["A", "B"], "required": True, "section": "S", "help_text": "H"},
        {**base, "key": "field_5", "label": "??", "type": "impervious_table", "rows": ["Roof"]},
        {**base, "key": "none", "label": "None", "type": "radio", "options": []},
    ]


def test_a_date_rule_must_name_another_date_on_the_form(admin_client):
    made = ok(agree(admin_client, "POST", "/api/forms", json={"title": "Stay", "fields": [
        *STAY, {"key": "self", "label": "Self", "type": "date", "not_before": "self"},
        {"key": "gone", "label": "Gone", "type": "date", "not_before": "removed"},
        {"key": "text", "label": "Text", "not_before": "from"}, {"key": "after_text", "label": "After", "type": "date", "not_before": "text"},
    ]}), 201)
    assert {f["key"]: f["not_before"] for f in made["fields"] if "not_before" in f} == {"to": "from"}


def test_wrong_forms_are_not_saved(admin_client):
    long = [{"label": f"Q{n}", "help_text": "x" * 1000} for n in range(80)]
    for call, status, detail in (
        (agree(admin_client, "POST", "/api/forms", json={"title": "A", "fields": long}), 413, "Form fields definition exceeds 64 KB limit"),
        (admin_client.patch("/api/forms/999999", json={"title": "A"}), 404, "Form not found"),
        (admin_client.delete("/api/forms/999999"), 404, "Form not found"),
        (admin_client.get("/api/forms/999999/submissions.csv"), 404, "Form not found"),
        (admin_client.get("/api/forms/submissions/999999/pdf"), 404, "Submission not found"),
        (admin_client.patch("/api/forms/submissions/999999", json={"status": "new"}), 404, "Submission not found"),
    ):
        assert (call.status_code, call.json()["detail"]) == (status, detail)


@pytest.mark.parametrize(("over", "status"), [
    ({"closes_at": "2020-01-02"}, 200), ({"closes_at": "2020-01-02", "is_public": False}, 404), ({}, 404), ("today", 404),
])
def test_the_link_of_a_closed_form_says_that_it_has_closed(admin_client, anon_client, over, status):
    make_form(admin_client, closes_at="2019-01-02")  # another one, closed on another day
    form = make_form(admin_client, **({"closes_at": day(0)} if over == "today" else over))
    res = anon_client.get(f"/api/forms/public/{form}/closed")
    assert res.status_code == status
    if status == 200:
        assert res.json() == {"title": "Survey", "closed_on": "2020-01-02"}
    slug = sql("SELECT slug FROM city_forms WHERE id = %s", form)[0]
    by_name = anon_client.get(f"/api/forms/public/{slug}/closed")
    assert (by_name.status_code, by_name.json()) == (res.status_code, res.json())


def test_the_spreadsheet_has_the_notes_of_staff(admin_client, anon_client):
    form = make_form(admin_client, FIELDS[0])
    number = ok(answer(anon_client, form, {"name": "Pat"}), 201)["id"]
    ok(admin_client.patch(f"/api/forms/submissions/{number}", json={"staff_notes": "Called back"}))
    assert admin_client.get(f"/api/forms/{form}/submissions.csv").text.rstrip().endswith(",Pat,Called back")


def test_an_answer_is_marked_and_a_deleted_form_takes_its_answers_along(admin_client, anon_client):
    form = make_form(admin_client, FIELDS[0])
    number = ok(answer(anon_client, form, {"name": "Pat"}), 201)["id"]
    url = f"/api/forms/submissions/{number}"
    assert ok(admin_client.patch(url, json={"staff_notes": " Called "})) == {"id": number, "status": "new", "staff_notes": "Called"}
    assert ok(admin_client.patch(url, json={"status": "reviewed"})) == {"id": number, "status": "reviewed", "staff_notes": "Called"}
    [listed] = ok(admin_client.get(f"/api/forms/{form}/submissions"))
    assert (listed["responses"], listed["status"], listed["staff_notes"]) == ({"name": "Pat"}, "reviewed", "Called")
    assert ok(agree(admin_client, "DELETE", f"/api/forms/{form}")) == {"deleted": True, "id": form}
    assert saved() == []


def test_a_sender_who_has_had_enough_confirmations_gets_no_more(admin_client, anon_client, mail, monkeypatch):
    from app.limits import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    for _ in range(3):
        rate_limit.check_public_confirm_email_rate_limit("pat@example.com", "form")
    form = make_form(admin_client, *FIELDS)
    ok(answer(anon_client, form, ANSWERS, submitter_name="Pat", submitter_email="pat@example.com"), 201)
    assert [to for to, _, _ in mail()] == ["desk@example.com"]
    rate_limit.rate_limiter.reset()


@pytest.mark.parametrize(("fields", "message"), [
    ([], "Add a question before publishing, or uncheck Published on Public Portal"),
    ([{"label": "Pick", "type": "select", "required": True}], "'Pick' has no options to choose from. Add an option, or remove the question"),
    ([{"label": "Note"}, {"label": "Which", "type": "radio", "options": ["  "]}],
     "'Which' has no options to choose from. Add an option, or remove the question"),
])
@pytest.mark.parametrize("kind", ["form", "poll"])
def test_a_form_nobody_could_fill_in_is_not_published(admin_client, fields, message, kind):
    res = agree(admin_client, "POST", "/api/forms", json={"title": "Empty", "form_kind": kind, "fields": fields})
    assert (res.status_code, res.json()["detail"]) == (400, message)
    draft = ok(agree(admin_client, "POST", "/api/forms", json={"title": "Empty", "fields": fields, "is_public": False}), 201)["id"]
    res = admin_client.patch(f"/api/forms/{draft}", json={"is_public": True, "title": "Changed"})
    assert (res.status_code, res.json()["detail"]) == (400, message)
    kept = next(f for f in ok(admin_client.get("/api/forms")) if f["id"] == draft)
    assert (kept["is_public"], kept["title"]) == (False, "Empty")
    ok(admin_client.patch(f"/api/forms/{draft}", json={"title": "Still a draft"}))


def test_a_published_form_cannot_lose_all_its_questions(admin_client):
    form = make_form(admin_client)
    res = admin_client.patch(f"/api/forms/{form}", json={"fields": []})
    assert res.status_code == 400
    ok(admin_client.patch(f"/api/forms/{form}", json={"fields": [], "is_public": False}))
