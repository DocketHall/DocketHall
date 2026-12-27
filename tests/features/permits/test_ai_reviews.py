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

"""Staff ask the assistant to check a permit against the City Code. Each report is kept with the permit."""

import pytest

from tests.support.assistant import fake_provider, sql
from tests.support.payments import make_permit, turn_off

CHECKS = ("completeness", "code_check")


def switch(admin, *, enabled=True, **features):
    features = {"permit_completeness_check": True, "permit_code_check": True, **features}
    assert admin.patch("/api/modules/admin/ai_assistant", json={"enabled": enabled, "features": features}).status_code == 200


@pytest.fixture()
def permit(admin_client):
    switch(admin_client)
    return make_permit(admin_client, admin_client)


def check(client, permit, kind="completeness"):
    return client.post(f"/api/ai/permits/{permit['id']}/evaluate", json={"check_type": kind})


def reviews(client, permit):
    res = client.get(f"/api/ai/permits/{permit['id']}/reviews")
    assert res.status_code == 200, res.text
    return res.json()


def test_a_report_is_kept_with_the_permit(admin_client, permit, monkeypatch):
    fake_provider(monkeypatch, "Nothing is missing.")
    assert reviews(admin_client, permit) == {
        "enabled": True, "configured": True, "checks": dict.fromkeys(CHECKS, True),
        "reviews": [], "up_to_date": dict.fromkeys(CHECKS, False),
    }
    made = check(admin_client, permit).json()["review"]
    assert (made["check_type"], made["report"]) == ("completeness", "Nothing is missing.")
    listed = reviews(admin_client, permit)
    assert listed["reviews"] == [{**made, "is_current": True}]
    assert listed["up_to_date"] == {"completeness": True, "code_check": False}
    audited = sql("SELECT target_type, target_id, summary FROM core_audit_log WHERE action = 'ai.permit_evaluate'")
    number = permit["permit_number"]
    assert [tuple(entry) for entry in audited] == [("permits", number, f"{number} (completeness)")]


def test_a_permit_is_checked_again_only_after_it_changed(admin_client, permit, monkeypatch):
    sent = fake_provider(monkeypatch, "Nothing is missing.")
    first = check(admin_client, permit).json()["review"]
    again = check(admin_client, permit).json()
    assert again == {"cached": True, "message": "Permit has not changed since the last check.", "review": {**first, "is_current": True}}
    assert len(sent) == 1
    sql("UPDATE permits SET updated_at = now() + interval '1 minute' WHERE id = %s", permit["id"])
    assert reviews(admin_client, permit)["up_to_date"]["completeness"] is False
    assert "cached" not in check(admin_client, permit).json()
    assert len(sent) == 2 and len(reviews(admin_client, permit)["reviews"]) == 2


def test_an_empty_report_is_not_kept(admin_client, permit, monkeypatch):
    fake_provider(monkeypatch, "")
    assert check(admin_client, permit).status_code == 502
    assert reviews(admin_client, permit)["reviews"] == []


@pytest.mark.parametrize("reading", [True, False])
def test_the_model_gets_only_the_tools_for_a_check(admin_client, permit, monkeypatch, reading):
    switch(admin_client, permit_document_reading=reading)
    sent = fake_provider(monkeypatch, "Nothing is missing.")
    assert check(admin_client, permit).status_code == 200
    tools = {d["name"] for d in sent[0]["tools"][0]["functionDeclarations"]}
    assert tools == {"get_permit_details", "search_city_code", "get_city_code_section"} | ({"read_permit_document"} if reading else set())


def test_each_check_has_its_own_switch(admin_client, permit, monkeypatch):
    sent = fake_provider(monkeypatch, "Nothing is missing.")
    switch(admin_client, permit_completeness_check=False)
    refused = check(admin_client, permit)
    assert refused.status_code == 403 and "Completeness Check is disabled" in refused.text
    assert reviews(admin_client, permit)["checks"] == {"completeness": False, "code_check": True}
    assert sent == [] and check(admin_client, permit, "code_check").status_code == 200


def test_there_are_no_checks_while_the_assistant_is_off(admin_client, permit, monkeypatch):
    sent = fake_provider(monkeypatch, "Nothing is missing.")
    assert check(admin_client, permit).status_code == 200
    switch(admin_client, enabled=False)
    assert reviews(admin_client, permit) == {
        "enabled": False, "configured": False, "checks": dict.fromkeys(CHECKS, False),
        "reviews": [], "up_to_date": dict.fromkeys(CHECKS, False),
    }
    assert check(admin_client, permit).status_code == 403
    assert len(sent) == 1


def test_there_are_no_checks_while_permits_are_off(admin_client, permit, monkeypatch):
    sent = fake_provider(monkeypatch, "Nothing is missing.")
    turn_off("permits")
    assert check(admin_client, permit).status_code == 404
    assert admin_client.get(f"/api/ai/permits/{permit['id']}/reviews").status_code == 404
    assert sent == []


def test_a_missing_permit_or_an_unknown_check_is_refused(admin_client, permit, monkeypatch):
    sent = fake_provider(monkeypatch, "Nothing is missing.")
    assert check(admin_client, {"id": 0}).status_code == 404
    assert check(admin_client, permit, "zoning").status_code == 422
    assert sent == []


@pytest.mark.parametrize(("written", "shown"), [
    ("Per `get_permit_details`, the fee is paid.", "Per the permit record, the fee is paid."),
    ("The get_permit_details tool shows no survey.", "The permit record shows no survey."),
    ("I called read_permit_document(id=4) and search_city_code().", "I called the attached documents and the City Code search."),
    ("The get_city_code_section function has it.", "The City Code has it."),
    ("Use the **`get_permit_details`** tool.", "Use the permit record."),
    ("Nothing is missing.", "Nothing is missing."),
])
def test_a_report_does_not_name_the_assistants_tools(admin_client, permit, monkeypatch, written, shown):
    sent = fake_provider(monkeypatch, written)
    assert check(admin_client, permit).json()["review"]["report"] == shown
    assert "Never name the tools" in str(sent[0])
