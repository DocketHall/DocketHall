"""The text of the current city code is law in use, so only repealed text can be exempt."""
import pytest

from tests.features.documents.test_each_kind_of_stored_pdf import make_section
from tests.support.payments import ok, sql

EXEMPTION = {
    "triage_status": "archived_exempt", "exempt_reason": "Kept for history", "exemption_type": "archived_web",
    "document_date": "2015-06-01", "conditions": {"kept_for_reference": True, "unchanged_since_archiving": True},
}


def state(section):
    return sql("SELECT triage_status FROM pdf_triage_status WHERE source_type = 'codification' AND source_id = %s", section)[0]


@pytest.mark.parametrize("kind", ["archived_web", "preexisting_document"])
def test_a_current_section_cannot_get_either_exemption(admin_client, kind):
    section = make_section(admin_client)
    conditions = {"posted_before_compliance_date": True, "not_used_and_not_instructions": True} if kind == "preexisting_document" else EXEMPTION["conditions"]
    refused = admin_client.put(f"/api/pdf/triage/codification/{section}", json={**EXEMPTION, "exemption_type": kind, "conditions": conditions})
    assert refused.status_code == 400 and "current city code" in refused.json()["detail"]


@pytest.mark.parametrize(("title", "repealed"), [
    ("Repealed.", True), ("Fences (repealed)", True), ("Fences. Repealed by Ord. 5", True), ("Fences [Repealed]", True),
    ("Repealed ordinances not revived", False), ("Effect of repealed ordinances", False), ("Fences", False),
])
def test_the_title_says_whether_a_section_is_repealed(admin_client, title, repealed):
    section = make_section(admin_client)
    sql("UPDATE code_sections SET title = %s WHERE id = %s", title, section)
    answer = admin_client.put(f"/api/pdf/triage/codification/{section}", json=EXEMPTION)
    assert answer.status_code == (200 if repealed else 400)


def test_the_exemption_ends_when_the_text_is_law_again(admin_client):
    section = make_section(admin_client)
    sql("UPDATE code_sections SET title = 'Fences (repealed)' WHERE id = %s", section)
    ok(admin_client.put(f"/api/pdf/triage/codification/{section}", json=EXEMPTION))
    sql("UPDATE code_sections SET title = 'Fences' WHERE id = %s", section)
    assert state(section) == "active"
