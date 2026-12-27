"""The forms, posts and answers a demo site starts with, and the House Watch form's dates."""
import json

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree


@pytest.fixture()
def seeded(api_client):
    from app.db import pool
    from app.modules.communications.blog import schema as blog
    from app.modules.communications.forms import schema as forms

    with pool.connection() as conn:
        forms.add_demo_data(conn)
        blog.add_demo_data(conn)


def _form(client, slug):
    return next(f for f in ok(client.get("/api/forms/public")) if f["slug"] == slug)


def _watch(client, form, **dates):
    return client.post(f"/api/forms/public/{form}/submit", json={"responses": {
        "property_address": "1 Elm St", "emergency_contact": "Sam 555-0100", "vehicles_notes": "None", **dates}})


def test_house_watch_refuses_a_return_before_the_departure(anon_client, seeded):
    form = _form(anon_client, "house-watch")["id"]
    refused = _watch(anon_client, form, departure_date="2030-06-10", return_date="2030-06-09")
    assert (refused.status_code, refused.json()["detail"][0]["msg"]) == (400, "'Return Date' cannot be before 'Departure Date'")
    ok(_watch(anon_client, form, departure_date="2030-06-10", return_date="2030-06-10"), 201)


def test_staff_read_answers_in_the_order_the_form_asks(admin_client, anon_client, seeded):
    form = _form(anon_client, "house-watch")["id"]
    ok(_watch(anon_client, form, departure_date="2030-06-10", return_date="2030-06-12"), 201)
    sql("UPDATE city_form_submissions SET responses = responses || '{\"removed_question\": \"kept\"}'::jsonb")

    answers = ok(admin_client.get(f"/api/forms/{form}/submissions"))[0]["responses"]

    assert list(answers) == [
        "property_address", "departure_date", "return_date", "emergency_contact", "vehicles_notes", "removed_question"]


def test_a_new_site_has_no_note_to_staff_in_public_and_one_way_to_ask_for_records(anon_client, seeded):
    assert "data-request" not in [f["slug"] for f in ok(anon_client.get("/api/forms/public"))]
    assert "Tip for Staff" not in sql("SELECT body FROM blog_posts WHERE slug = 'welcome-to-our-community-blog'")[0]


# ------------------------------------------------------------------ cities that already have the form

DATES = [{"key": "departure_date", "type": "date"}, {"key": "note", "type": "text"}, {"key": "return_date", "type": "date"}]


def _upgraded(slug, fields):
    from app.db import pool
    from app.modules.communications.migrations import MIGRATIONS

    sql("INSERT INTO city_forms (slug, title, fields) VALUES (%s, 'Form', %s::jsonb)", slug, json.dumps(fields))
    added = next(m for m in MIGRATIONS if m.name == "house_watch_return_not_before_departure")
    assert added.repeat_on_restore, "a backup made before this keeps the old form"
    with pool.connection() as conn:
        added.apply(conn)
    return sql("SELECT fields FROM city_forms WHERE slug = %s", slug)[0]


def test_an_existing_house_watch_form_is_held_to_the_order_of_its_dates(api_client):
    assert _upgraded("house-watch", DATES) == [DATES[0], DATES[1], {**DATES[2], "not_before": "departure_date"}]


@pytest.mark.parametrize(("slug", "fields"), [
    ("boat-watch", DATES),
    ("house-watch", DATES[1:]),
    ("house-watch", [DATES[0], {**DATES[2], "type": "text"}]),
    ("house-watch", [DATES[0], {**DATES[2], "not_before": "signed_date"}]),
])
def test_other_forms_are_left_as_they_were(api_client, slug, fields):
    assert _upgraded(slug, fields) == fields


@pytest.mark.parametrize(("kind", "did"), [("form", "submitting"), ("poll", "voting in")])
def test_the_confirmation_email_says_what_was_done(admin_client, anon_client, kind, did):
    from app.crypto import decrypt_secret
    from app.db import pool
    from tests.support.outbox import mail_settings

    mail_settings()
    question = {"key": "q", "label": "Which park?", "type": "text"}
    form = ok(agree(admin_client, "POST", "/api/forms", json={"title": "Parks", "fields": [question], "form_kind": kind}), 201)["id"]
    ok(anon_client.post(f"/api/forms/public/{form}/submit", json={
        "responses": {"q": "North"}, "submitter_email": f"{kind}@example.com"}), 201)
    with pool.connection() as conn:
        queued = conn.execute("SELECT payload FROM core_outbox WHERE recipient = %s", (f"{kind}@example.com",)).fetchall()

    assert [f"Thank you for {did} 'Parks'." in json.loads(decrypt_secret(r["payload"]))["body"] for r in queued] == [True]


@pytest.mark.parametrize(("change", "public"), [
    ("SELECT 1", False),
    ("UPDATE city_forms SET slug = 'ask-for-records'", True),
    ("UPDATE city_forms SET created_by = 'clerk'", True),
    ("UPDATE city_forms SET updated_at = created_at + interval '1 day'", True),
    ("UPDATE core_modules SET enabled = FALSE WHERE module_id = 'records'", True),
    ("""UPDATE core_modules SET features = '{"foia_requests": false}' WHERE module_id = 'records'""", True),
    ("""UPDATE core_modules SET features = '{"foia_requests": true}' WHERE module_id = 'records'""", False),
])
def test_the_old_records_form_comes_down_where_records_requests_are_taken(api_client, change, public):
    from app.db import pool
    from app.modules.communications.migrations import MIGRATIONS

    sql("INSERT INTO city_forms (slug, title, created_by) VALUES ('data-request', 'Records', 'system')")
    sql(change)
    added = next(m for m in MIGRATIONS if m.name == "one_way_to_ask_for_records")
    assert added.repeat_on_restore, "a backup made before this shows the form again"
    with pool.connection() as conn:
        added.apply(conn)
    assert sql("SELECT is_public FROM city_forms")[0] is public


def test_the_example_volunteer_application_asks_how_to_reply(anon_client, seeded):
    assert _form(anon_client, "commission-application")["allow_anonymous"] is False


@pytest.mark.parametrize(("change", "anonymous"), [
    ("SELECT 1", False),
    ("UPDATE city_forms SET slug = 'join-a-board'", True),
    ("UPDATE city_forms SET created_by = 'clerk'", True),
    ("UPDATE city_forms SET updated_at = created_at + interval '1 day'", True),
])
def test_an_existing_volunteer_application_asks_how_to_reply(api_client, change, anonymous):
    from app.db import pool
    from app.modules.communications.migrations import MIGRATIONS

    sql("INSERT INTO city_forms (slug, title, created_by) VALUES ('commission-application', 'Volunteer', 'system')")
    sql(change)
    added = next(m for m in MIGRATIONS if m.name == "volunteers_say_how_to_reply")
    assert added.repeat_on_restore, "a backup made before this keeps the old form"
    with pool.connection() as conn:
        added.apply(conn)
    assert sql("SELECT allow_anonymous FROM city_forms")[0] is anonymous
