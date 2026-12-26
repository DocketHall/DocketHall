"""What the assistant is told about writing text that goes out under the city's name."""


def test_staff_drafts_may_not_add_rules_of_their_own(api_client):
    from app.ai_assistant.prompts import instructions

    told = instructions(public_mode=False)

    assert "Never add a rule or detail of your own" in told
    assert "say what is missing instead. New items are private" in told
