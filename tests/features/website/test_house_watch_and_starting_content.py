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


@pytest.mark.parametrize(("kind", "did"), [("form", "submitting"), ("poll", "voting in")])
def test_the_confirmation_email_says_what_was_done(admin_client, anon_client, kind, did):
    from app.credentials.crypto import decrypt_secret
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


def test_the_example_volunteer_application_asks_how_to_reply(anon_client, seeded):
    assert _form(anon_client, "commission-application")["allow_anonymous"] is False
