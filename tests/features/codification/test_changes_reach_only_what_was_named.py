
"""A change to one section of the City Code, or a new number, reaches no other section."""

from app.modules.codification import services
from tests.support.agendas import make_agenda
from tests.support.backup import make_chapter, make_section
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree

URL = "/api/codification"


def test_publishing_one_section_adds_nothing_to_another_ones_history(admin_client):
    chapter = make_chapter(admin_client)
    named, other = (make_section(admin_client, chapter, uid(), body="Text.", is_published=False) for _ in range(2))

    def revisions():
        return sql("SELECT count(*) FROM code_revisions WHERE section_id = %s", other)[0]

    before = revisions()
    ok(agree(admin_client, "POST", f"{URL}/sections/bulk-action", json={"section_ids": [named], "action": "publish"}))
    assert revisions() == before


def test_an_article_may_share_a_number_with_a_section_of_another_chapter(admin_client):
    make_section(admin_client, number="9", node_type="article")
    make_section(admin_client, number="9")


def test_subscribers_hear_the_number_of_the_section_that_was_adopted(admin_client, monkeypatch):
    chapter, number = make_chapter(admin_client), uid()
    make_section(admin_client, chapter, uid())
    sent: list[str] = []
    monkeypatch.setattr(services, "notify_topic_subscribers", lambda topic, subject, body, **kw: sent.append(subject))
    agenda = make_agenda(admin_client, "Ordinance on dogs")
    item = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    ok(admin_client.patch(item, json={"minutes_action": "Passed"}))
    ok(agree(admin_client, "POST", f"{item}/adopt-to-code", json={
        "chapter_id": chapter, "section_number": number, "ordinance_number": "7", "body": "Leash dogs."}))
    [subject] = sent
    assert f"City Code Added: § {number} —" in subject


def test_the_text_to_tidy_up_is_that_of_the_section_named(admin_client):
    from app.db import pool
    from app.modules.codification.text_queries import lock_section_to_reformat, section_to_reformat

    make_section(admin_client, number="1-1", body="First")
    second = make_section(admin_client, number="1-2", body="Second")
    with pool.connection() as conn:
        for read in (section_to_reformat, lock_section_to_reformat):
            assert read(conn, second)["body"] == "Second"
            assert read(conn, second + 1) is None


def test_the_clerk_is_told_why_the_text_of_a_pdf_was_not_used():
    from app.modules.codification.section_text import _attached_without_text
    from app.refusals import Refusal

    assert _attached_without_text(Refusal("It has too many pages.")).endswith("its text was not used. It has too many pages.")
    assert _attached_without_text(ValueError("internal detail")) == "The PDF was attached, but its text could not be extracted."


def test_a_pdf_is_attached_to_the_section_named(admin_client):
    from app.db import pool
    from app.modules.codification.text_queries import attach_pdf

    other, named = (make_section(admin_client, number=number) for number in ("1-1", "1-2"))
    with pool.connection() as conn:
        attach_pdf(conn, named, "new.pdf")
    assert [sql("SELECT object_key FROM code_sections WHERE id = %s", section)[0] == "new.pdf" for section in (other, named)] == [False, True]
