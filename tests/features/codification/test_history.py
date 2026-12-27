"""The history of a City Code section, as staff read it."""

from tests.support.backup import make_section
from tests.support.payments import ok
from tests.support.questions import agree


def test_each_change_shows_the_text_before_and_after_newest_first(admin_client):
    section = make_section(admin_client, body="Five feet.")
    for text, ordinance in (("Ten feet.", "2026-1"), ("Twelve feet.", "2026-2")):
        ok(agree(admin_client, "PATCH", f"/api/codification/sections/{section}", json={
            "body": text, "ordinance_ref": ordinance, "change_summary": f"By {ordinance}"}))
    newest, middle, *_ = ok(admin_client.get(f"/api/codification/sections/{section}/revisions"))
    assert (newest["previous_body"], newest["new_body"], newest["ordinance_number"]) == ("Ten feet.", "Twelve feet.", "2026-2")
    assert (middle["previous_body"], middle["new_body"], middle["ordinance_number"]) == ("Five feet.", "Ten feet.", "2026-1")
    assert newest["change_summary"] == "By 2026-2" and newest["edited_by"] and newest["created_at"]


def test_a_section_shows_only_its_own_history(admin_client):
    first, second = make_section(admin_client, body="One."), make_section(admin_client, number="1-2", body="Two.")
    ok(agree(admin_client, "PATCH", f"/api/codification/sections/{first}", json={"body": "Uno."}))
    assert "Uno." not in [r["new_body"] for r in ok(admin_client.get(f"/api/codification/sections/{second}/revisions"))]
