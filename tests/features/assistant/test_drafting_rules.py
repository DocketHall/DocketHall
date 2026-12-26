"""What the assistant is told about writing text that goes out under the city's name."""

from tests.support.assistant import ADMIN, command, fake_provider
from tests.support.integrations import staff
from tests.support.payments import ok


def test_staff_drafts_may_not_add_rules_of_their_own(api_client):
    from app.ai_assistant.prompts import instructions

    told = instructions(ADMIN)

    assert "Never add a rule or detail of your own" in told
    assert "say what is missing instead. New items are private" in told


def test_staff_are_offered_only_what_their_account_allows(admin_client, monkeypatch):
    sent = fake_provider(monkeypatch, "Hello")
    rules = []
    for client in (staff("complaints.manage"), staff("complaints.manage", "notices.manage"), admin_client):
        ok(command(client, json={"prompt": "Tell residents about the road works"}))
        rules.append(sent[-1]["systemInstruction"]["parts"][0]["text"])
    limited, may_post, everything = rules
    assert "Never offer, suggest, draft or propose anything that their account does not allow" in limited
    allowed = limited.split("allows only the following: ")[1].split(". Never offer")[0]
    assert "Investigate Complaints" in allowed and "Public Notices" not in allowed
    assert "Public Notices" in may_post.split("allows only the following: ")[1].split(". Never offer")[0]
    assert "their account" not in everything
