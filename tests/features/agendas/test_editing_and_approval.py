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

"""Editing and approval."""

from __future__ import annotations

import datetime as dt
import io
import sys
import threading
import unittest
import uuid
from unittest.mock import MagicMock, patch

import pytest

from tests.support.accounts import choose_own_password
from tests.support.rows import row
from tests.support.agendas import HELD, finalize, get_agenda, make_agenda, patch_agenda
from tests.support.paths import REPO
from tests.support.questions import agree


@pytest.fixture()
def notices(monkeypatch):
    from app import announcements, webhooks
    from app.modules.agendas import publishing

    sent = []
    for module in (announcements, publishing):
        monkeypatch.setattr(module, "notify_topic_subscribers", lambda topic, *a, **k: sent.append(topic))
    monkeypatch.setattr(webhooks, "dispatch_webhook_event", lambda event, data, **_: sent.append(event))
    return sent

OUTCOME = {
    "minutes_action": "Approved",
    "minutes_vote": "2-0",
    "minutes_motion_by": "Member A",
    "minutes_second_by": "Member B",
    "minutes_notes": "Discussed at length",
    "minutes_roll_call": [{"member": "Member A", "vote": "aye"}, {"member": "Member B", "vote": "aye"}],
}

def record_outcome(client, agenda_id, item_id, **fields):
    res = client.patch(f"/api/agendas/{agenda_id}/items/{item_id}", json={**OUTCOME, **fields})
    assert res.status_code == 200, res.text

def add_todo(client, title, **fields):
    res = client.post("/api/agendas/backlog", json={"title": title, **fields})
    assert res.status_code == 201, res.text
    return next(i for i in res.json() if i["title"] == title)

def submit(client, **fields):
    res = client.post("/api/agendas/council/submissions", json={"title": f"Proposal {uuid.uuid4().hex[:6]}", **fields})
    assert res.status_code == 201, res.text
    return res.json()["id"]

def attach(client, sub_id):
    return client.post(
        f"/api/agendas/council/submissions/{sub_id}/documents", files={"file": ("memo.txt", b"memo", "text/plain")}
    )

@pytest.fixture()
def chapter_id(admin_client):
    prefix = str(uuid.uuid4().int)[:6]
    res = admin_client.post(
        "/api/codification/chapters", json={"code_prefix": prefix, "title": "Test chapter", "is_published": True}
    )
    assert res.status_code in (200, 201), res.text
    return res.json()["id"]

def adopt(client, agenda, chapter_id, **fields):
    return agree(
        client, "POST", f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/adopt-to-code",
        json={"chapter_id": chapter_id, "section_number": "9.01", "ordinance_number": "ORD-1", **fields},
    )

def packet_text(rows):
    from app.modules.agendas.agenda_pdf import build_agenda_packet_pdf
    from pypdf import PdfReader

    data = "\n".join(["Account,Amount"] + [f"Row{i},{i}" for i in range(rows)]).encode()
    agenda = {
        "title": "Meeting", "body": "City Council", "meeting_date": "2027-03-01", "meeting_time": "18:00",
        "items": [{
            "position": 1, "title": "Budget", "section": "", "description": "",
            "documents": [{"position": 1, "title": "Ledger", "filename": "l.csv", "doc_type": "CSV", "object_key": "k"}],
        }],
    }
    pdf = build_agenda_packet_pdf(agenda, lambda key: data, preferences={"city_name": "Testville"})
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"

class _FakeConnBase:
    """Minimal context-manager connection stub supporting conn.transaction()."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def transaction(self):
        return self


def test_finalizing_through_rest_notifies_once(admin_client, notices):
    agenda = make_agenda(admin_client)
    done = finalize(admin_client, agenda["id"])
    assert done["finalized_at"] and done["status"] == "Finalized Agendas"
    assert [e["action"] for e in done["activity_log"]].count("moved to Finalized Agendas") == 1
    finalize(admin_client, agenda["id"])
    assert notices == ["agendas", "agenda.finalized"]


def test_finalize_service_matches_rest(admin_client, notices):
    from app.modules.agendas.publishing import finalize_agenda, notify_agenda_finalized
    from app.db import pool

    user = {"username": "clerk", "role": "admin"}
    agenda_id = make_agenda(admin_client)["id"]
    patch_agenda(admin_client, agenda_id, scheduled_publish_at="2099-01-01T00:00:00Z")
    with pool.connection() as conn, conn.transaction():
        agenda, changed = finalize_agenda(conn, agenda_id, user)
        assert notices == []
        assert changed and agenda["status"] == "Finalized Agendas"
        notify_agenda_finalized(agenda, user, conn=conn)
    assert notices == ["agendas", "agenda.finalized"]
    with pool.connection() as conn:
        assert finalize_agenda(conn, agenda_id, user)[1] is False
        assert conn.execute("SELECT scheduled_publish_at FROM agendas WHERE id = %s", (agenda_id,)).fetchone()[0] is None


def test_changing_details_of_a_finalized_agenda_is_marked_and_logged(admin_client):
    agenda_id = make_agenda(admin_client)["id"]
    patch_agenda(admin_client, agenda_id, meeting_date="2027-03-02")
    assert finalize(admin_client, agenda_id)["amended_at"] is None
    assert patch_agenda(admin_client, agenda_id, meeting_date="2027-03-02")["amended_at"] is None
    changed = patch_agenda(admin_client, agenda_id, meeting_date="2027-03-09")
    assert changed["amended_at"]
    entry = next(e for e in changed["activity_log"] if e["action"] == "details_amended")
    assert "2027-03-02 → 2027-03-09" in entry["note"]


def test_details_can_be_saved_after_the_body_is_removed_from_preferences(admin_client):
    from app.db import pool

    agenda_id = make_agenda(admin_client)["id"]
    with pool.connection() as conn:
        conn.execute("UPDATE agendas SET body = 'Retired Board' WHERE id = %s", (agenda_id,))
    saved = patch_agenda(admin_client, agenda_id, body="Retired Board", meeting_time="19:00")
    assert (saved["body"], saved["meeting_time"]) == ("Retired Board", "19:00")
    assert admin_client.patch(f"/api/agendas/{agenda_id}", json={"body": "Unknown Board"}).status_code == 400


def test_generating_a_draft_keeps_typed_notes_and_copies_no_items_into_them(admin_client):
    agenda = make_agenda(admin_client, "Paving contract")
    agenda_id, item_id = agenda["id"], agenda["items"][0]["id"]
    patch_agenda(admin_client, agenda_id, minutes_notes="Meeting called to order at 6:30 PM.")
    record_outcome(admin_client, agenda_id, item_id)
    draft = admin_client.post(f"/api/agendas/{agenda_id}/generate-minutes-draft").json()
    assert draft["minutes_notes"] == "Meeting called to order at 6:30 PM."
    assert draft["minutes_status"] == "draft"


def test_generating_a_draft_takes_out_a_text_draft_written_earlier(admin_client):
    agenda_id = make_agenda(admin_client, "Paving contract")["id"]
    old = "DRAFT MINUTES — Meeting (City Council)\n1. Paving contract\n\n[End of auto-generated draft]"
    patch_agenda(admin_client, agenda_id, minutes_notes=f"Called to order.\n\n{old}\nAdjourned.")
    draft = admin_client.post(f"/api/agendas/{agenda_id}/generate-minutes-draft").json()
    assert draft["minutes_notes"] == "Called to order.\nAdjourned."


def test_generating_a_draft_fills_in_empty_attendance_from_the_roll_calls(admin_client):
    agenda = make_agenda(admin_client, "One", "Two")
    agenda_id = agenda["id"]
    other = make_agenda(admin_client, "Elsewhere")["id"]
    calls = (
        [("Ruiz", "aye"), ("Lee", "absent"), ("Kim", "absent"), ("Ito", ""), ("", "aye")],
        [("Lee", "nay"), ("Ruiz", "abstain"), ("Kim", "absent")],
    )
    for item, call in zip(agenda["items"], calls, strict=True):
        votes = [{"member": member, "vote": vote} for member, vote in call]
        res = admin_client.patch(f"/api/agendas/{agenda_id}/items/{item['id']}", json={"minutes_roll_call": votes})
        assert res.status_code == 200, res.text
    url = f"/api/agendas/{agenda_id}/generate-minutes-draft"
    assert admin_client.post(url).json()["minutes_attendance"] == "Present: Ruiz, Lee\nAbsent: Kim"
    assert get_agenda(admin_client, other)["minutes_attendance"] == ""
    patch_agenda(admin_client, agenda_id, minutes_attendance="All present")
    assert admin_client.post(url).json()["minutes_attendance"] == "All present"


def test_a_draft_without_roll_calls_leaves_attendance_empty(admin_client):
    agenda_id = make_agenda(admin_client, "Item")["id"]
    draft = admin_client.post(f"/api/agendas/{agenda_id}/generate-minutes-draft").json()
    assert draft["minutes_attendance"] == ""


def test_generating_a_draft_does_not_undo_a_concurrent_approval(admin_client):
    from app.db import pool

    agenda_id = make_agenda(admin_client, "Item")["id"]
    result = {}
    with pool.connection() as conn, conn.transaction():
        conn.execute(
            "UPDATE agendas SET minutes_status = 'approved', minutes_notes = 'Final' WHERE id = %s", (agenda_id,)
        )
        worker = threading.Thread(
            target=lambda: result.update(res=admin_client.post(f"/api/agendas/{agenda_id}/generate-minutes-draft"))
        )
        worker.start()
        worker.join(timeout=1.5)
    worker.join(timeout=15)
    assert result["res"].status_code == 409
    after = get_agenda(admin_client, agenda_id)
    assert (after["minutes_status"], after["minutes_notes"]) == ("approved", "Final")


def test_live_board_hides_votes_until_broadcast_or_approved(admin_client, anon_client):
    agenda = make_agenda(admin_client, "First", "Second")
    agenda_id = agenda["id"]
    second = agenda["items"][1]["id"]
    finalize(admin_client, agenda_id)
    record_outcome(admin_client, agenda_id, second)
    admin_client.patch(f"/api/agendas/{agenda_id}/live-board", json={"live_item_id": second})

    def board():
        return anon_client.get(f"/api/agendas/public/{agenda_id}/live-board").json()

    hidden = board()
    assert hidden["live_board_active"] is False
    assert hidden["active_item"]["title"] == "Second"
    assert hidden["active_item"]["minutes_roll_call"] == []
    assert hidden["active_item"]["tally"] == {"aye": 0, "nay": 0, "abstain": 0}
    assert all(not i["minutes_vote"] and not i["minutes_action"] for i in hidden["items_summary"])

    admin_client.patch(f"/api/agendas/{agenda_id}/live-board", json={"live_board_active": True})
    shown = board()
    assert shown["active_item"]["id"] == second
    assert shown["active_item"]["tally"]["aye"] == 2

    admin_client.patch(f"/api/agendas/{agenda_id}/live-board", json={"live_board_active": False})
    patch_agenda(admin_client, agenda_id, meeting_date=HELD, minutes_status="approved")
    assert board()["active_item"]["minutes_vote"] == "2-0"


def test_agenda_detail_reports_the_broadcast_state(admin_client):
    agenda = make_agenda(admin_client, "First")
    item_id = agenda["items"][0]["id"]
    assert agenda["live_board_active"] is False
    admin_client.patch(
        f"/api/agendas/{agenda['id']}/live-board", json={"live_item_id": item_id, "live_board_active": True}
    )
    loaded = get_agenda(admin_client, agenda["id"])
    assert (loaded["live_board_active"], loaded["live_item_id"]) == (True, item_id)


@pytest.mark.parametrize("how", ["item", "section", "backlog"])
def test_moved_items_do_not_keep_their_recorded_outcome(admin_client, how):
    source = make_agenda(admin_client, "Tabled matter")
    target_id = make_agenda(admin_client)["id"]
    source_id, item_id = source["id"], source["items"][0]["id"]
    record_outcome(admin_client, source_id, item_id)
    if how == "item":
        res = admin_client.post(f"/api/agendas/{source_id}/items/{item_id}/move", json={"target_agenda_id": target_id})
    elif how == "section":
        res = admin_client.post(
            f"/api/agendas/{source_id}/sections/move", json={"section": "New Business", "target_agenda_id": target_id}
        )
    else:
        res = admin_client.post(f"/api/agendas/{source_id}/items/{item_id}/move-to-backlog")
        assert res.status_code == 200, res.text
        assert admin_client.post(
            f"/api/agendas/backlog/{item_id}/assign", json={"target_agenda_id": target_id}
        ).status_code == 200
    assert res.status_code == 200, res.text
    assert any("Vote: 2-0" in e["note"] for e in res.json()["activity_log"])
    moved = get_agenda(admin_client, target_id)["items"][0]
    assert moved["title"] == "Tabled matter"
    assert moved["minutes_roll_call"] == []
    for field in ("minutes_action", "minutes_vote", "minutes_motion_by", "minutes_second_by", "minutes_notes"):
        assert moved[field] == ""


def test_assigning_a_todo_through_the_service_keeps_recurring_ones(admin_client):
    from app.modules.agendas.backlog import assign_backlog_item_to_agenda
    from app.db import pool

    user = {"username": "clerk", "role": "admin", "id": None}
    agenda_id = make_agenda(admin_client)["id"]
    monthly = add_todo(admin_client, f"Monthly report {uuid.uuid4().hex[:6]}", recurrence="monthly", target_date="2027-03-01")
    once = add_todo(admin_client, f"One-off {uuid.uuid4().hex[:6]}")
    admin_client.post(
        f"/api/agendas/backlog/{monthly['id']}/documents", files={"file": ("report.txt", b"figures", "text/plain")}
    )
    with pool.connection() as conn, conn.transaction():
        placed = assign_backlog_item_to_agenda(conn, monthly["id"], agenda_id, user, section="Reports")
        assert placed != monthly["id"]
        assert assign_backlog_item_to_agenda(conn, once["id"], agenda_id, user) == once["id"]

    backlog = {i["id"]: i for i in admin_client.get("/api/agendas/backlog").json()}
    assert backlog[monthly["id"]]["target_date"] == "2027-04-01"
    assert once["id"] not in backlog
    items = {i["title"]: i for i in get_agenda(admin_client, agenda_id)["items"]}
    assert items[monthly["title"]]["section"] == "Reports"
    assert [d["filename"] for d in items[monthly["title"]]["documents"]] == ["report.txt"]


def test_completing_a_recurring_todo_uses_the_city_date(admin_client, monkeypatch):
    from app.modules.agendas import backlog

    monkeypatch.setattr(backlog, "city_today", lambda conn=None: dt.date(2027, 1, 31))
    todo = add_todo(admin_client, f"Undated {uuid.uuid4().hex[:6]}", recurrence="monthly")
    res = admin_client.patch(f"/api/agendas/backlog/{todo['id']}", json={"todo_status": "done"})
    assert next(i for i in res.json() if i["id"] == todo["id"])["target_date"] == "2027-02-28"


def test_council_targets_follow_configured_categories(admin_client):
    from app.db import pool

    agenda_id = make_agenda(admin_client)["id"]
    final_id = make_agenda(admin_client)["id"]
    finalize(admin_client, final_id)
    with pool.connection() as conn:
        conn.execute("UPDATE agendas SET status = 'Drafting' WHERE id = %s", (agenda_id,))
    targets = {t["id"] for t in admin_client.get("/api/agendas/council/targets").json()}
    assert agenda_id in targets and final_id not in targets
    submit(admin_client, target_agenda_id=agenda_id)
    assert admin_client.post(
        "/api/agendas/council/submissions", json={"title": "Late", "target_agenda_id": final_id}
    ).status_code == 400


def test_editing_a_submission_changes_only_sent_fields(admin_client):
    agenda_id = make_agenda(admin_client)["id"]
    sub_id = submit(admin_client, description="Background", target_agenda_id=agenda_id, target_date="2090-03-01")
    finalize(admin_client, agenda_id)
    url = f"/api/agendas/council/submissions/{sub_id}"
    res = admin_client.patch(url, json={"title": "Renamed"})
    assert res.status_code == 200, res.text
    row = next(s for s in admin_client.get("/api/agendas/council/submissions").json() if s["id"] == sub_id)
    assert (row["title"], row["description"], row["target_agenda_id"], row["target_date"]) == (
        "Renamed", "Background", agenda_id, "2090-03-01",
    )
    assert admin_client.patch(url, json={"target_date": None}).json()["target_date"] is None
    assert admin_client.patch(url, json={"title": " "}).status_code == 422


def test_late_attachments_follow_the_item_to_its_current_agenda(admin_client):
    first, second = make_agenda(admin_client)["id"], make_agenda(admin_client)["id"]
    sub_id = submit(admin_client)
    item_id = admin_client.post(
        f"/api/agendas/council/submissions/{sub_id}/accept", json={"agenda_id": first}
    ).json()["item_id"]
    assert admin_client.post(
        f"/api/agendas/{first}/items/{item_id}/move", json={"target_agenda_id": second}
    ).status_code == 200
    finalize(admin_client, first)
    assert attach(admin_client, sub_id).status_code == 201
    assert len(get_agenda(admin_client, second)["items"][0]["documents"]) == 1

    finalize(admin_client, second)
    assert attach(admin_client, sub_id).status_code == 400
    from app.db import pool
    with pool.connection() as conn:
        doc_id = conn.execute(
            "UPDATE council_submission_documents SET approval_status = 'pending' WHERE submission_id = %s RETURNING id",
            (sub_id,),
        ).fetchone()[0]
    res = admin_client.post(f"/api/agendas/council/submissions/{sub_id}/documents/{doc_id}/approve")
    assert res.status_code == 400
    assert len(get_agenda(admin_client, second)["items"][0]["documents"]) == 1


def test_codifying_with_blank_text_keeps_the_existing_section(admin_client, chapter_id):
    from app.db import pool

    agenda = make_agenda(admin_client, "Ordinance on fences")
    admin_client.patch(
        f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}", json={"description": "Agenda summary"}
    )
    record_outcome(admin_client, agenda["id"], agenda["items"][0]["id"], minutes_action="Passed")
    assert adopt(admin_client, agenda, chapter_id).status_code == 400
    res = adopt(admin_client, agenda, chapter_id, body="Fences may be six feet.", section_title="Fences", is_published=False)
    assert res.status_code == 200, res.text
    assert adopt(admin_client, agenda, chapter_id, ordinance_number="ORD-2").status_code == 200
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT title, body, ordinance_ref, is_published FROM code_sections WHERE id = %s", (res.json()["section_id"],)
        ).fetchone()
    assert row == ("Fences", "Fences may be six feet.", "ORD-2", False)


def test_codifying_does_not_change_approved_minutes(admin_client, chapter_id):
    agenda = make_agenda(admin_client, "Ordinance on signs")
    record_outcome(
        admin_client, agenda["id"], agenda["items"][0]["id"], minutes_roll_call=[{"member": "A", "vote": "aye"}]
    )
    patch_agenda(admin_client, agenda["id"], meeting_date=HELD, minutes_status="approved")
    recorded = get_agenda(admin_client, agenda["id"])["items"][0]
    assert adopt(admin_client, agenda, chapter_id, body="Signs.").status_code == 200
    item = get_agenda(admin_client, agenda["id"])["items"][0]
    assert (item["minutes_action"], item["ordinance_number"]) == (recorded["minutes_action"], "")


@pytest.mark.parametrize("outcome", [
    {"minutes_action": "Failed"},
    {"minutes_action": "Tabled"},
    {"minutes_action": "", "minutes_roll_call": [{"member": "A", "vote": "aye"}, {"member": "B", "vote": "nay"}]},
])
def test_items_that_did_not_pass_cannot_be_codified(admin_client, chapter_id, outcome):
    agenda = make_agenda(admin_client, "Ordinance on trees")
    record_outcome(admin_client, agenda["id"], agenda["items"][0]["id"], **outcome)
    assert adopt(admin_client, agenda, chapter_id, body="Trees.").status_code == 409


def test_packets_include_long_csv_attachments_and_say_when_rows_are_cut():
    text = packet_text(400)
    assert "Row399" in text and "truncated" not in text
    text = packet_text(1200)
    assert "Row998" in text and "Row1100" not in text
    assert "truncated to first 1000 rows" in " ".join(text.split())


def test_scheduled_publishing_finalizes_like_staff_do(admin_client, notices):
    from app.modules.agendas.publishing import run_scheduled_publishing
    from app.db import pool

    agenda = make_agenda(admin_client, "Budget")
    with pool.connection() as conn:
        conn.execute("UPDATE agendas SET scheduled_publish_at = now() - interval '1 minute' WHERE id = %s", (agenda["id"],))
    assert run_scheduled_publishing() == 1
    assert run_scheduled_publishing() == 0
    published = get_agenda(admin_client, agenda["id"])
    assert published["finalized_at"]
    assert published["status"].startswith("Finalized")
    assert notices == ["agendas", "agenda.finalized"]


def test_agenda_adopt_and_archive_require_target_module_permissions(admin_client, anon_client):
    suffix = uuid.uuid4().hex[:8]
    uname = f"agenda_only_{suffix}"
    u_res = admin_client.post(
        "/api/users",
        json={
            "username": uname,
            "email": f"{uname}@example.com",
            "role": "read_only",
            "permissions": ["agendas.manage"],
        },
    )
    assert u_res.status_code == 201, u_res.text
    pw = u_res.json()["generated_password"]

    ag = admin_client.post(
        "/api/agendas",
        json={"title": f"Council {suffix}", "body": "City Council", "meeting_date": "2026-10-01"},
    )
    assert ag.status_code == 201, ag.text
    agenda_id = ag.json()["id"]

    it = admin_client.post(
        f"/api/agendas/{agenda_id}/items",
        json={"title": "Ordinance 2026-99", "description": "Test ordinance"},
    )
    assert it.status_code == 201, it.text
    item_id = it.json()["items"][0]["id"]

    # Sign in as agenda-only staff
    choose_own_password(anon_client, uname, pw)

    # Must be denied when adopting to City Code without codification.manage
    adopt_res = anon_client.post(
        f"/api/agendas/{agenda_id}/items/{item_id}/adopt-to-code",
        json={"chapter_id": 1, "section_number": "1.99", "ordinance_number": "Ord 2026-99"},
    )
    assert adopt_res.status_code == 403, adopt_res.text

    # Must be denied when archiving to Public Records without records.manage
    arch_res = anon_client.post(
        f"/api/agendas/{agenda_id}/items/{item_id}/archive-to-records",
        json={"title": "Archived Ordinance", "category": "Ordinance"},
    )
    assert arch_res.status_code == 403, arch_res.text


class EditingAndApprovalTests(unittest.TestCase):
    def test_warn_on_leave_custom_category_blocks_mutations_and_ai_tools(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.agendas import helpers as ag_helpers
        from app.modules.agendas import items as ag_items
        from app.ai_assistant.executor import run_table_tool
        from fastapi import HTTPException

        custom_cats = [
            {"name": "Drafts", "warn_on_leave": False},
            {"name": "Adopted Packet", "warn_on_leave": True},
        ]

        class _FinalizedAgendaConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "SELECT status, finalized_at FROM agendas" in s:
                    # Agenda 1 is in custom finalized category 'Adopted Packet'; Agenda 2 is Drafts
                    res.fetchone.return_value = row(status="Adopted Packet", finalized_at=None) if params[0] == 1 else row(status="Drafts", finalized_at=None)
                elif "SELECT id, title, status, finalized_at FROM agendas" in s:
                    res.fetchone.return_value = row(id=1, title="Council Meeting", status="Adopted Packet", finalized_at=None)
                elif "SELECT categories FROM agenda_preferences" in s:
                    res.fetchone.return_value = row(categories=custom_cats)
                elif "SELECT title FROM agenda_items" in s:
                    res.fetchone.return_value = row(title="Budget Item")
                elif "SELECT title FROM agendas" in s:
                    res.fetchone.return_value = row(title="Next Meeting")
                elif "SELECT body FROM agendas" in s:
                    res.fetchone.return_value = row(body="City Council")
                return res

        conn = _FinalizedAgendaConn()
        # require_agenda_not_finalized rejects custom warn_on_leave category
        with self.assertRaises(HTTPException) as ctx:
            ag_helpers.require_agenda_not_finalized(conn, 1)
        self.assertEqual(ctx.exception.status_code, 400)

        fake_pool = MagicMock()
        fake_pool.connection.return_value = conn
        staff = {"id": 1, "username": "clerk", "role": "admin_staff"}

        with patch.object(ag_items, "pool", fake_pool), patch.object(ag_items, "require_not_demo_mode"):
            with self.assertRaises(HTTPException) as c1:
                ag_items.reorder_items(1, ag_items.ReorderItemsIn(item_ids=[10, 11]), staff)
            self.assertEqual(c1.exception.status_code, 400)

            with self.assertRaises(HTTPException) as c2:
                ag_items.delete_item(1, 10, staff)
            self.assertEqual(c2.exception.status_code, 400)

            with self.assertRaises(HTTPException) as c3:
                ag_items.move_item(1, 10, ag_items.MoveItemIn(target_agenda_id=2, copy=False), staff)
            self.assertEqual(c3.exception.status_code, 400)

            with self.assertRaises(HTTPException) as c4:
                ag_items.move_item_to_backlog(1, 10, None, staff)
            self.assertEqual(c4.exception.status_code, 400)

            with self.assertRaises(HTTPException) as c5:
                ag_items.move_section(1, ag_items.MoveSectionIn(section="Consent", target_agenda_id=2, copy=False), staff)
            self.assertEqual(c5.exception.status_code, 400)

        # AI add_agenda_item and update_agenda_item also block custom warn_on_leave category
        r_add, _ = run_table_tool(conn, "add_agenda_item", {"agenda_id": 1, "title": "Late Item"}, staff, "clerk")
        self.assertFalse(r_add["ok"])
        self.assertIn("finalized", r_add["error"].lower())

        r_upd, _ = run_table_tool(conn, "update_agenda_item", {"agenda_id": 1, "item_id": 10, "title": "Edited"}, staff, "clerk")
        self.assertFalse(r_upd["ok"])
        self.assertIn("finalized", r_upd["error"].lower())


def test_a_new_item_joins_its_section_instead_of_going_last(admin_client):
    created = admin_client.post(
        "/api/agendas", json={"title": "Section order", "body": "City Council", "meeting_date": "2027-01-12"}
    )
    assert created.status_code == 201, created.text
    url = f"/api/agendas/{created.json()['id']}/items"
    for title, section in [("Call to order", "Opening"), ("Reports", "New Business"), ("Adjournment", "Closing")]:
        assert admin_client.post(url, json={"title": title, "section": section}).status_code == 201

    res = admin_client.post(url, json={"title": "Salt contract", "section": "New Business"})

    assert res.status_code == 201, res.text
    items = res.json()["items"]
    assert [i["title"] for i in items] == ["Call to order", "Reports", "Salt contract", "Adjournment"]
    assert [i["position"] for i in items] == [1, 2, 3, 4]


def test_an_unfinished_roll_call_entry_is_not_attendance():
    """A member with no vote, or a vote with nobody named, shows nobody as there."""
    from app.modules.agendas.minutes import _attendance_from_roll_calls

    entries = [{"member": "Ito", "vote": ""}, {"member": "", "vote": "aye"}]
    assert _attendance_from_roll_calls([{"minutes_roll_call": entries}]) == ""
