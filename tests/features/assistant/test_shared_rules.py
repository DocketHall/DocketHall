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

"""Shared rules."""

from __future__ import annotations

import uuid

import pytest

from app.saving.ask_first import AskFirst
from tests.support.assistant import agreed
from tests.support.days import day


@pytest.fixture()
def run(admin_client):
    from app import ai_assistant

    me = admin_client.get("/api/me").json()

    def call(name, **args):
        return ai_assistant.execute_tool(name, args, me)

    return call

def _ok(res, status=200):
    assert res.status_code == status, res.text
    return res.json()

def _permit(admin, fee=""):
    tag = uuid.uuid4().hex[:8]
    t = _ok(admin.post("/api/permits/admin/types", json={"name": f"Type {tag}"}), 201)
    u = _ok(admin.post("/api/permits/admin/uses", json={"permit_type_id": t["id"], "name": f"Use {tag}", "fee_amount": fee}), 201)
    return _ok(admin.post("/api/permits", json={
        "permit_type_id": t["id"], "permit_use_id": u["id"], "applicant_name": "Alex Applicant",
        "applicant_email": "alex@example.com", "property_address": "1 Test St", "accepted_terms": True,
    }), 201)

def _agenda(admin):
    prefs = _ok(admin.get("/api/agendas/preferences"))
    return _ok(admin.post("/api/agendas", json={
        "title": f"Meeting {uuid.uuid4().hex[:6]}", "body": prefs["bodies"][0], "meeting_date": day(), "meeting_time": "6:30 PM",
    }), 201)


def test_permit_with_a_balance_cannot_be_closed_by_the_assistant(admin_client, run):
    p = _permit(admin_client, fee="$50.00")
    with pytest.raises(AskFirst, match=r"\$50\.00"):
        run("update_permit_status", permit_number=p["permit_number"], status="closed")
    assert _ok(admin_client.get(f"/api/permits/{p['id']}"))["status"] == p["status"]


def test_assistant_status_change_is_in_the_permit_history(admin_client, run):
    p = _permit(admin_client)
    res, card = run("update_permit_status", permit_number=p["permit_number"], status="under_review")
    assert res["ok"], res
    assert card["tool"] == "update_permit_status"
    detail = _ok(admin_client.get(f"/api/permits/{p['id']}"))
    assert detail["status"] == "under_review" and "under_review" in str(detail)


def test_assistant_status_change_sends_what_the_screen_sends(admin_client, run, monkeypatch):
    from app.modules.permits import edits
    from app.modules.permits.status import changes as status_changes

    sent = []
    monkeypatch.setattr(edits, "notify_permit_staff", lambda event, _permit, what, *a, **k: sent.append((event, what)))
    monkeypatch.setattr(status_changes, "send_direct_email", lambda to, _subject, text, **k: sent.append((to[0], text)) or 1)
    screen, assistant = _permit(admin_client, fee="$50.00"), _permit(admin_client, fee="$50.00")
    _ok(admin_client.patch(f"/api/permits/{screen['id']}", json={"status": "approved"}))
    by_screen = [(to, text.replace(screen["permit_number"], "#")) for to, text in sent]
    sent.clear()
    assert run("update_permit_status", permit_number=assistant["permit_number"], status="approved")[0]["ok"]
    assert [(to, text.replace(assistant["permit_number"], "#")) for to, text in sent] == by_screen
    assert [to for to, _ in by_screen] == ["alex@example.com", "permits_updated"] and "$50.00" in by_screen[0][1]


def _draft(admin):
    submitted = _permit(admin)
    return _ok(admin.post("/api/permits", json={
        "permit_type_id": submitted["permit_type_id"], "permit_use_id": submitted["permit_use_id"], "applicant_name": "Alex Applicant",
        "property_address": "1 Test St", "save_as_draft": True,
    }), 201)


def test_a_draft_cannot_be_decided_or_put_on_an_agenda(admin_client, run):
    from app.refusals import Refusal

    from app.ai_assistant.proposals import resolve_action

    draft, agenda = _draft(admin_client), _agenda(admin_client)
    for tool, args in (("update_permit_status", {"status": "approved"}), ("push_permit_to_agenda", {"agenda_id": agenda["id"]})):
        args["permit_number"] = draft["permit_number"]
        res, card = run(tool, **args)
        assert res["ok"] is False and "draft" in res["error"] and card is None
        with pytest.raises(Refusal, match="draft"):
            resolve_action(tool, args, [])
    assert admin_client.post(f"/api/permits/{draft['id']}/push-to-agenda").status_code == 409
    assert _ok(admin_client.get(f"/api/permits/{draft['id']}"))["status"] == "draft"
    assert _ok(admin_client.get(f"/api/agendas/{agenda['id']}"))["items"] == []


def test_a_permit_put_on_an_agenda_is_in_its_history_and_the_audit_log(admin_client, run):
    from app.db import pool

    p, agenda = _permit(admin_client), _agenda(admin_client)
    res, _ = run("push_permit_to_agenda", permit_number=p["permit_number"], agenda_id=agenda["id"])
    note = f"Item #{res['item_id']} on agenda #{agenda['id']}"
    with pool.connection() as conn:
        assert conn.execute("SELECT note FROM permit_activity_log WHERE permit_id = %s AND action = 'Pushed to Agenda'", (p["id"],)).fetchone()[0] == note
        logged = conn.execute("SELECT summary FROM core_audit_log WHERE action = 'permits.pushed_to_agenda' AND target_id = %s", (str(p["id"]),))
        assert logged.fetchone()[0] == note


@pytest.mark.parametrize(("tool", "args", "told"), [
    ("update_permit_status", {"status": "approved"}, "applicant can see"),
    ("push_permit_to_agenda", {}, "anyone can read"),
])
def test_the_confirmation_says_who_will_see_a_permit_change(admin_client, tool, args, told):
    from app.ai_assistant.proposals import resolve_action

    agenda = {"agenda_id": _agenda(admin_client)["id"]} if tool == "push_permit_to_agenda" else {}
    assert told in resolve_action(tool, {"permit_number": _permit(admin_client)["permit_number"], **args, **agenda}, [])[2]


def test_assistant_finalize_notifies_subscribers_once(admin_client, run, monkeypatch):
    from app.messages import webhooks
    from app.subscriptions import announcements

    sent = []
    monkeypatch.setattr(announcements, "notify_topic_subscribers", lambda topic, *a, **k: sent.append(topic))
    monkeypatch.setattr(webhooks, "dispatch_webhook_event", lambda event, data, **_: sent.append(event))
    agenda = _agenda(admin_client)
    agreed("finalize_agenda", agenda_id=agenda["id"], reason="Emergency meeting")
    assert run("finalize_agenda", agenda_id=agenda["id"])[0]["ok"]
    assert sent == ["agendas", "agenda.finalized"]


def test_assistant_keeps_recurring_todos_in_the_backlog(admin_client, run):
    title = f"Monthly report {uuid.uuid4().hex[:6]}"
    listed = _ok(admin_client.post("/api/agendas/backlog", json={"title": title, "recurrence": "monthly", "target_date": day()}), 201)
    todo = next(i for i in listed if i["title"] == title)
    res, _ = run("assign_todo_to_agenda", todo_id=todo["id"], agenda_id=_agenda(admin_client)["id"])
    assert res["ok"], res
    assert todo["id"] in [i["id"] for i in _ok(admin_client.get("/api/agendas/backlog"))]


def test_refused_requests_are_reported_as_errors(run):
    assert run("finalize_agenda", agenda_id=99999999)[0]["ok"] is False
    assert run("update_code_section", section_number="no-such-section", title="X")[0] == {"ok": False, "error": "Code section not found"}


def test_confirmation_lists_every_value_that_will_be_saved():
    from app.ai_assistant import describe_proposed_action

    text = describe_proposed_action("update_user_role", {"username": "pat", "role": "admin"})
    assert "username: pat" in text and "role: admin" in text
    text = describe_proposed_action("create_notice", {"title": "Water", "body": "z" * 900, "is_public": False})
    assert "is public: no" in text and "z" * 900 in text


@pytest.mark.parametrize("tool", ["create_notice", "update_blog_post", "update_page", "update_foia_request"])
def test_published_content_is_closed_in_demo_mode(run, monkeypatch, tool):
    monkeypatch.setenv("DEMO_MODE", "true")
    res, _ = run(tool, title="x")
    assert "Demo Mode" in res["error"]


def test_assistant_cannot_add_a_fee_to_a_closed_permit(admin_client, run):
    p = _permit(admin_client)
    _ok(admin_client.patch(f"/api/permits/{p['id']}", json={"status": "closed"}))
    res, card = run("add_permit_fee", permit_number=p["permit_number"], amount_dollars=50, description="Late fee")
    assert res["ok"] is False and "closed" in res["error"].lower() and card is None


def test_assistant_cannot_decide_a_submission_twice(admin_client, run):
    sub = _ok(admin_client.post("/api/agendas/council/submissions", json={"title": "Dog park", "description": "Add a dog park"}), 201)
    assert run("decide_council_submission", submission_id=sub["id"], decision="decline", review_note="No money")[0]["ok"]
    res, card = run("decide_council_submission", submission_id=sub["id"], decision="decline", review_note="No money")
    assert res["ok"] is False and card is None


def test_assistant_utility_bill_is_carried_into_the_account_balance(admin_client, run):
    from app.db import pool

    number = f"AI-{uuid.uuid4().hex[:8].upper()}"
    _ok(admin_client.post("/api/utilities/accounts", json={
        "account_number": number, "customer_name": "Pat Resident", "service_address": "1 Test St",
    }), 201)
    res, _ = run("create_utility_bill", account_number=number, payer_name="Pat Resident", service_address="1 Test St", amount_due="42.10")
    assert res["ok"], res
    with pool.connection() as conn:
        assert conn.execute("SELECT previous_balance_cents FROM utility_accounts WHERE account_number = %s", (number,)).fetchone()[0] == 4210


def test_uncredited_payments_are_action_items(admin_client):
    from app.db import pool

    with pool.connection() as conn:
        pid = conn.execute(
            "INSERT INTO unapplied_payments (session_id, item_type, bill_type, reference_number, amount_cents, reason) "
            "VALUES (%s, 'bill', 'utility', 'UTL-1', 4210, 'bill is paid') RETURNING id", (uuid.uuid4().hex,),
        ).fetchone()[0]
    items = _ok(admin_client.get("/api/notifications/pending"))["items"]
    item = next(i for i in items if i["key"] == f"payment-unapplied-{pid}")
    assert "$42.10" in item["title"] and item["route"] == "#utilities-manage/ledger"


def test_interrupted_upgrade_can_be_started_again(tmp_path, monkeypatch):
    import json
    import os
    import time

    from app.setup import updates

    monkeypatch.setattr(updates, "UPGRADE_DIR", str(tmp_path))
    status = tmp_path / "status.json"
    status.write_text(json.dumps({"state": "running"}))
    os.utime(status, (time.time(),) * 2)  # on another date the clock of the files stays as it is
    assert updates._read_upgrade_state()[1]["state"] == "running"
    old = time.time() - 7200
    os.utime(status, (old, old))
    state = updates._read_upgrade_state()[1]
    assert state["state"] == "failed"
    assert "/var/log/dockethall/upgrade.log" in state["message"]
