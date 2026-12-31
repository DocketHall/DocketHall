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
"""Moving a meeting between categories, publishing it, reopening it, and changing what the public can already see."""

import datetime as dt

import pytest

from tests.support.agendas import HELD, finalize, get_agenda, make_agenda, patch_agenda
from tests.support.complaints import staff
from tests.support.outbox import mail_settings
from tests.support.days import day
from tests.support.payments import ok, sql
from tests.support.questions import agree

DRAFTS, REVIEW, ADOPTED, FINAL = "In-Progress Agendas", "In Review", "Adopted", "Finalized Agendas"


@pytest.fixture()
def clerk(api_app):
    """May do everything with agendas, but is not an administrator."""
    return staff(api_app, "agendas.manage")


@pytest.fixture()
def categories(admin_client):
    """"Adopted" is final because the city marked it, "Finalized Agendas" because of its name."""
    names = [(DRAFTS, False), (REVIEW, False), (ADOPTED, True), (FINAL, False)]
    ok(admin_client.put("/api/agendas/preferences", json={
        "categories": [{"name": name, "warn_on_leave": final} for name, final in names]}))


def rows(query, *params):
    from app.db import pool

    with pool.connection() as conn:
        return [tuple(row) for row in conn.execute(query, params).fetchall()]


def refused(client, agenda_id, **fields):
    """Why a change was refused. Nothing may have been saved."""
    before = stored(agenda_id)
    res = client.patch(f"/api/agendas/{agenda_id}", json=fields)
    assert res.status_code >= 400, res.text
    assert stored(agenda_id) == before
    detail = res.json()["detail"]
    return res.status_code, detail if isinstance(detail, str) else detail[0]["msg"]


def stored(agenda_id):
    return (rows("SELECT * FROM agendas WHERE id = %s", agenda_id),
            rows("SELECT * FROM agenda_status_log WHERE agenda_id = %s ORDER BY id", agenda_id),
            rows("SELECT * FROM core_audit_log ORDER BY id"),
            rows("SELECT * FROM agenda_packet_queue"), rows("SELECT * FROM core_outbox"))


def log(agenda_id):
    """What the meeting's own log says, oldest first."""
    return rows("SELECT action, note FROM agenda_status_log WHERE agenda_id = %s ORDER BY id", agenda_id)


def audited(agenda_id):
    return rows("SELECT action, summary FROM core_audit_log WHERE target_type = 'agendas' AND target_id = %s "
                "AND action <> 'agenda.created' ORDER BY id", str(agenda_id))


def queued(agenda_id):
    return bool(rows("SELECT 1 FROM agenda_packet_queue WHERE agenda_id = %s", agenda_id))


# ------------------------------------------------------------------ categories


def test_moving_between_open_categories_is_logged_once(clerk, admin_client, categories):
    agenda = make_agenda(admin_client)["id"]
    moved = patch_agenda(clerk, agenda, status=f" {REVIEW} ")
    assert (moved["status"], moved["finalized_at"], moved["amended_at"]) == (REVIEW, None, None)
    patch_agenda(clerk, agenda, status=REVIEW)
    assert log(agenda) == [("created", ""), (f"moved to {REVIEW}", "")]
    assert audited(agenda) == [] and not queued(agenda)


def test_an_agenda_can_be_taken_out_of_every_category(admin_client):
    agenda = make_agenda(admin_client)["id"]
    assert patch_agenda(admin_client, agenda, status=" ")["status"] == ""
    assert log(agenda)[-1] == (f"removed from {DRAFTS}", "")


def test_unknown_agendas_bodies_and_categories_are_refused(admin_client):
    assert admin_client.patch("/api/agendas/99999999", json={"title": "X"}).json() == {"detail": "Agenda not found"}
    agenda = make_agenda(admin_client)["id"]
    body = (400, "Body must be one of the configured agenda bodies")
    category = (400, "Category must be one of the configured agenda categories")
    assert refused(admin_client, agenda, body="Unknown Board") == body
    assert refused(admin_client, agenda, status="Unknown") == category
    assert refused(admin_client, agenda, body="Unknown Board", status="Unknown") == body  # The body is looked at first.


@pytest.mark.parametrize("category", [ADOPTED, FINAL])
def test_a_clerk_can_publish_an_agenda(clerk, admin_client, categories, category):
    agenda = make_agenda(admin_client, title="June")["id"]
    done = patch_agenda(clerk, agenda, status=category)
    assert done["status"] == category and done["finalized_at"] and done["amended_at"] is None
    assert log(agenda)[1:] == [(f"moved to {category}", "")]
    assert audited(agenda) == [("agenda.finalized", "Finalized agenda 'June'")]
    assert queued(agenda)


@pytest.mark.parametrize("target", [DRAFTS, ""])
@pytest.mark.parametrize("category", [ADOPTED, FINAL])
def test_only_an_administrator_reopens_a_published_agenda(clerk, admin_client, categories, category, target):
    agenda = make_agenda(admin_client, title="June")["id"]
    patch_agenda(admin_client, agenda, status=category)
    patch_agenda(admin_client, agenda, meeting_time="19:15")
    assert refused(clerk, agenda, status=target) == (403, "Only an administrator can take a published agenda off the website")
    reopened = patch_agenda(admin_client, agenda, status=target, title="June again")
    assert (reopened["status"], reopened["finalized_at"], reopened["amended_at"]) == (target, None, None)
    assert log(agenda)[-1][0] == (f"moved to {target}" if target else f"removed from {category}")
    assert audited(agenda)[-1] == ("agenda.unfinalized", "Un-finalized agenda 'June again'")
    assert patch_agenda(clerk, agenda, status=FINAL)["finalized_at"]


def test_a_locked_agenda_is_published_like_any_other(clerk, admin_client, categories):
    """The city marked its category as final only later, so it is closed to changes, but residents never saw it."""
    agenda = make_agenda(admin_client, title="June")["id"]
    sql("UPDATE agendas SET status = %s WHERE id = %s", ADOPTED, agenda)
    assert patch_agenda(clerk, agenda, status=ADOPTED)["finalized_at"] is None, "Saving it as it is does not publish it"
    asked = clerk.patch(f"/api/agendas/{agenda}", json={"status": FINAL})
    assert asked.status_code == 409 and "June" in asked.text
    sql("UPDATE agendas SET meeting_date = NULL WHERE id = %s", agenda)
    assert "Set the meeting date" in refused(clerk, agenda, status=FINAL)[1]
    sql("UPDATE agendas SET meeting_date = %s WHERE id = %s", day(60), agenda)
    done = patch_agenda(clerk, agenda, status=FINAL, title="June 4")
    assert done["status"] == FINAL and done["finalized_at"] and done["amended_at"] is None
    assert audited(agenda)[-1] == ("agenda.finalized", "Finalized agenda 'June 4'") and queued(agenda)


def test_moving_between_final_categories_does_not_publish_again(clerk, admin_client, categories):
    agenda = make_agenda(admin_client)["id"]
    first = patch_agenda(admin_client, agenda, status=FINAL)
    sql("DELETE FROM agenda_packet_queue")
    moved = patch_agenda(clerk, agenda, status=ADOPTED)
    assert (moved["status"], moved["finalized_at"], moved["amended_at"]) == (ADOPTED, first["finalized_at"], None)
    assert log(agenda)[-1] == (f"moved to {ADOPTED}", "")
    assert [action for action, _ in audited(agenda)] == ["agenda.finalized"]
    assert not queued(agenda)


@pytest.mark.parametrize("category", [ADOPTED, FINAL])
def test_leaving_a_final_category_counts_even_if_the_agenda_was_never_stamped(clerk, admin_client, categories, category):
    """Agendas can be in a category that the city marked as final only later."""
    agenda = make_agenda(admin_client)["id"]
    sql("UPDATE agendas SET status = %s WHERE id = %s", category, agenda)
    assert refused(clerk, agenda, status=DRAFTS)[0] == 403
    patch_agenda(admin_client, agenda, status=DRAFTS)
    assert audited(agenda)[0][0] == "agenda.unfinalized"


# ------------------------------------------------------------------ publishing


@pytest.fixture()
def listeners():
    """A resident and another system that want to hear about published agendas."""
    mail_settings()
    sql("INSERT INTO public_subscriptions (email, topic, token, is_active) VALUES ('pat@example.com', 'agendas', 'token-for-pat', TRUE)")
    sql("INSERT INTO outbound_webhooks (name, target_url, secret, events, enabled) "
        "VALUES ('Archive', 'https://example.org/hook', 's', '[\"agenda.finalized\"]'::jsonb, TRUE)")
    sql("DELETE FROM core_outbox")


def messages():
    return [kind for kind, in rows("SELECT kind FROM core_outbox WHERE label IN ('agenda.finalized', 'subscription:agendas') ORDER BY id")]


def test_publishing_tells_subscribers_and_other_systems_once(admin_client, listeners):
    agenda = make_agenda(admin_client)["id"]
    finalize(admin_client, agenda)
    assert messages() == ["email", "webhook"]
    finalize(admin_client, agenda)
    assert messages() == ["email", "webhook"]


def test_publishing_and_its_messages_are_saved_together(admin_client, listeners, monkeypatch):
    from app.messages import webhooks

    def broken(*_args, **_kwargs):
        raise RuntimeError("stopped")

    agenda = make_agenda(admin_client)["id"]
    before = stored(agenda)
    monkeypatch.setattr(webhooks, "dispatch_webhook_event", broken)
    with pytest.raises(RuntimeError, match="stopped"):
        agree(admin_client, "PATCH", f"/api/agendas/{agenda}", json={"status": FINAL})
    assert stored(agenda) == before


def test_the_demo_publishes_without_telling_anyone(admin_client, listeners, monkeypatch):
    agenda = make_agenda(admin_client)["id"]
    monkeypatch.setenv("DEMO_MODE", "true")
    assert finalize(admin_client, agenda)["finalized_at"]
    assert messages() == []


# ------------------------------------------------------------------ changes after publishing


def test_every_changed_detail_of_a_published_agenda_is_recorded(clerk, admin_client):
    agenda = make_agenda(admin_client, title="June", meeting_date="2027-03-01", meeting_time="")["id"]
    finalize(admin_client, agenda)
    body = next(b for b in ok(admin_client.get("/api/agendas/preferences"))["bodies"] if b != "City Council")
    changed = patch_agenda(clerk, agenda, title=" July ", body=body, meeting_date="2027-07-01", meeting_time="19:00")
    note = (f"title: June → July; governing body: City Council → {body}; "
            "meeting date: 1 Mar 2027 → 1 Jul 2027; meeting time: (none) → 7:00 PM")
    assert changed["amended_at"] and changed["title"] == "July"
    assert log(agenda)[-1] == ("details_amended", note)
    assert audited(agenda)[-1] == ("agenda.details_amended", f"Amended finalized agenda #{agenda}: {note}")
    patch_agenda(clerk, agenda, meeting_time="")
    assert log(agenda)[-1] == ("details_amended", "meeting time: 7:00 PM → (none)")
    patch_agenda(clerk, agenda, title="6:15 PM Budget Meeting")
    assert log(agenda)[-1] == ("details_amended", "title: July → 6:15 PM Budget Meeting")


@pytest.mark.parametrize("fields", [{"title": " June "}, {"title": "June"}, {"minutes_notes": "Called to order"},
                                    {"minutes_attendance": "All"}, {"minutes_status": "approved"}, {}])
def test_other_changes_do_not_mark_a_published_agenda_as_amended(admin_client, fields):
    agenda = make_agenda(admin_client, title="June", meeting_date=HELD)["id"]
    finalize(admin_client, agenda)
    saved = patch_agenda(admin_client, agenda, **fields)
    assert (saved["title"], saved["amended_at"]) == ("June", None)
    assert log(agenda)[-1][0] == f"moved to {FINAL}"


def test_changing_a_draft_is_not_an_amendment(admin_client):
    agenda = make_agenda(admin_client, title="June")["id"]
    assert patch_agenda(admin_client, agenda, title="July")["amended_at"] is None
    assert log(agenda) == [("created", "")]
    published = patch_agenda(admin_client, agenda, title="August", status=FINAL)  # Both at once.
    assert (published["title"], published["amended_at"]) == ("August", None)
    assert audited(agenda) == [("agenda.finalized", "Finalized agenda 'August'")]


def test_a_later_amendment_keeps_the_mark(admin_client):
    agenda = make_agenda(admin_client)["id"]
    finalize(admin_client, agenda)
    marked = patch_agenda(admin_client, agenda, title="July")["amended_at"]
    assert patch_agenda(admin_client, agenda, minutes_notes="Text")["amended_at"] == marked


# ------------------------------------------------------------------ minutes

LOCKED = (403, "Only an administrator can modify approved minutes")


def test_approved_minutes_are_changed_only_by_an_administrator(clerk, admin_client):
    agenda = make_agenda(admin_client, title="June", meeting_date=HELD)["id"]
    patch_agenda(clerk, agenda, minutes_notes=" Called to order ", minutes_attendance=" All ")
    approved = patch_agenda(clerk, agenda, minutes_status="approved")
    assert (approved["minutes_notes"], approved["minutes_attendance"]) == ("Called to order", "All")
    patch_agenda(clerk, agenda, minutes_status="approved")
    assert audited(agenda) == [("agenda.minutes_approved", "Approved minutes for 'June'")]

    assert refused(clerk, agenda, minutes_status="draft") == (403, "Only an administrator can revert approved minutes")
    # These are printed on the minutes too.
    body = next(b for b in ok(admin_client.get("/api/agendas/preferences"))["bodies"] if b != "City Council")
    for fields in ({"minutes_notes": ""}, {"minutes_attendance": "None"}, {"title": "July"}, {"body": body},
                   {"meeting_date": "2027-07-01"}, {"meeting_time": "03:00"}):
        assert refused(clerk, agenda, **fields) == LOCKED
    # What stays the same, or is not printed, can be sent.
    patch_agenda(clerk, agenda, title=" June ", meeting_date=HELD, body="City Council", media_transcript="Text")
    assert finalize(clerk, agenda)["finalized_at"]

    assert patch_agenda(admin_client, agenda, minutes_notes="Corrected", title="July")["minutes_status"] == "approved"
    assert patch_agenda(admin_client, agenda, minutes_status="draft")["minutes_status"] == "draft"
    assert audited(agenda)[-1] == ("agenda.minutes_reverted", "Reverted approved minutes for 'July' to 'draft'")
    patch_agenda(clerk, agenda, minutes_notes="Open again")


def test_the_first_reason_for_refusing_is_the_one_given(clerk, admin_client):
    agenda = make_agenda(admin_client, meeting_date=HELD)["id"]
    patch_agenda(admin_client, agenda, status=FINAL, minutes_status="approved")
    everything = {"status": DRAFTS, "minutes_status": "draft", "minutes_notes": "X", "media_url": "nowhere",
                  "scheduled_publish_at": "soon", "title": "X"}
    seen = []
    for field in ("status", "minutes_status", "minutes_notes", "media_url", "scheduled_publish_at", "title"):
        seen.append(refused(clerk, agenda, **everything)[1])
        del everything[field]
    assert seen == [
        "Only an administrator can take a published agenda off the website",
        "Only an administrator can revert approved minutes",
        "Only an administrator can modify approved minutes",
        "Enter a web address that starts with https:// or http://",
        "scheduled_publish_at must be an ISO-8601 date/time",
        "Only an administrator can modify approved minutes",
    ]


# ------------------------------------------------------------------ scheduled publishing


def schedule(agenda_id):
    return sql("SELECT scheduled_publish_at FROM agendas WHERE id = %s", agenda_id)[0]


@pytest.mark.parametrize(("sent", "saved"), [
    ("2099-01-01T09:00:00Z", dt.datetime(2099, 1, 1, 9, tzinfo=dt.UTC)),
    (" 2099-01-01T09:00:00-06:00 ", dt.datetime(2099, 1, 1, 15, tzinfo=dt.UTC)),
    ("2099-01-01T09:00:00", dt.datetime(2099, 1, 1, 9, tzinfo=dt.UTC)),
])
def test_publishing_can_be_scheduled_and_cancelled(clerk, admin_client, sent, saved):
    agenda = make_agenda(admin_client)["id"]
    patch_agenda(clerk, agenda, scheduled_publish_at=sent)
    assert schedule(agenda) == saved
    patch_agenda(clerk, agenda, title="Renamed")
    assert schedule(agenda) == saved
    patch_agenda(clerk, agenda, scheduled_publish_at=" ")
    assert schedule(agenda) is None


def test_an_unreadable_schedule_is_refused(admin_client):
    agenda = make_agenda(admin_client)["id"]
    assert refused(admin_client, agenda, scheduled_publish_at="soon") == (400, "scheduled_publish_at must be an ISO-8601 date/time")


def test_publishing_by_hand_ends_the_schedule(admin_client):
    agenda = make_agenda(admin_client)["id"]
    patch_agenda(admin_client, agenda, scheduled_publish_at="2099-01-01T09:00:00Z")
    finalize(admin_client, agenda)
    assert schedule(agenda) is None


def test_a_scheduled_agenda_is_published_when_its_time_comes(admin_client, listeners):
    from app.modules.agendas import publishing

    due, later = make_agenda(admin_client, title="June")["id"], make_agenda(admin_client)["id"]
    patch_agenda(admin_client, later, scheduled_publish_at="2099-01-01T09:00:00Z")
    patch_agenda(admin_client, due, scheduled_publish_at=f"{day(1)}T09:00:00Z")
    sql("UPDATE agendas SET scheduled_publish_at = now() - interval '1 minute' WHERE id = %s", due)
    assert publishing.run_scheduled_publishing() == 1
    published = get_agenda(admin_client, due)
    assert published["status"] == FINAL and published["finalized_at"] and schedule(due) is None
    assert log(due)[1:] == [("publishing scheduled", ""), (f"moved to {FINAL}", ""), ("scheduled_publish", "Auto-published on schedule")]
    assert audited(due) == [("agenda.finalized", "Finalized agenda 'June'")]
    assert queued(due) and messages() == ["email", "webhook"]
    assert get_agenda(admin_client, later)["finalized_at"] is None


def test_a_scheduled_agenda_already_in_a_final_category_is_only_stamped(admin_client, listeners):
    from app.modules.agendas import publishing

    agenda = make_agenda(admin_client)["id"]
    sql("UPDATE agendas SET status = %s, scheduled_publish_at = now() - interval '1 hour' WHERE id = %s", FINAL, agenda)
    assert publishing.run_scheduled_publishing() == 1
    assert get_agenda(admin_client, agenda)["finalized_at"] and schedule(agenda) is None
    assert log(agenda)[1:] == [("scheduled_publish", "Auto-published on schedule")]
    assert messages() == [] and not queued(agenda)
    assert publishing.run_scheduled_publishing() == 0


def test_a_picture_without_a_description_does_not_stop_a_scheduled_publication(admin_client):
    """Meeting notice deadlines apply. Staff are asked for the description when they set the time."""
    from app.modules.agendas import publishing

    agenda = make_agenda(admin_client, "Budget")
    sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
        "VALUES (%s, 1, 'Map', 'map.PNG', 'image/png', 1, 'x', 'agendas/map.png')", agenda["items"][0]["id"])
    missing = (400, 'Add an image description before publishing: item 1 "Map"')
    assert refused(admin_client, agenda["id"], scheduled_publish_at="2099-01-01T09:00:00Z") == missing
    assert refused(admin_client, agenda["id"], status=FINAL) == missing
    patch_agenda(admin_client, agenda["id"], scheduled_publish_at="")
    sql("UPDATE agendas SET scheduled_publish_at = now() - interval '1 hour' WHERE id = %s", agenda["id"])
    assert publishing.run_scheduled_publishing() == 1
    assert get_agenda(admin_client, agenda["id"])["finalized_at"]


def test_an_agenda_with_no_meeting_date_cannot_be_published_or_scheduled(admin_client):
    agenda = make_agenda(admin_client, "Budget")
    url = f"/api/agendas/{agenda['id']}"
    sql("UPDATE agendas SET meeting_date = NULL WHERE id = %s", agenda["id"])
    for step in ({"status": "Finalized Agendas"}, {"scheduled_publish_at": "2099-01-01T09:00:00Z"}):
        res = admin_client.patch(url, json=step)
        assert res.status_code == 400, res.text
        assert res.json()["detail"][0]["loc"] == ["body", "meeting_date"]
    assert sql("SELECT finalized_at, scheduled_publish_at FROM agendas WHERE id = %s", agenda["id"]) == (None, None)
    # Other changes are still saved, and a date sent with the schedule counts.
    assert admin_client.patch(url, json={"title": "Budget meeting"}).status_code == 200
    res = agree(admin_client, "PATCH", url, json={"meeting_date": "2099-02-01", "scheduled_publish_at": "2099-01-01T09:00:00Z"})
    assert res.status_code == 200, res.text
    assert res.json()["scheduled_publish_at"].startswith("2099-01-01T09:00:00")
    cancelled = agree(admin_client, "PATCH", url, json={"scheduled_publish_at": ""})
    assert cancelled.json()["scheduled_publish_at"] is None
