"""What the city's settings put in the meeting packet, and what approval puts on the minutes."""

import io

import pytest
from pypdf import PdfReader

from tests.support.agendas import HELD, make_agenda, patch_agenda


def _pages(client, agenda, kind) -> list[str]:
    res = client.get(f"/api/agendas/{agenda['id']}/{kind}.pdf")
    assert res.status_code == 200, res.text
    return [" ".join((p.extract_text() or "").split()) for p in PdfReader(io.BytesIO(res.content)).pages]


@pytest.fixture()
def packet(admin_client):
    """Makes a packet of two items, with these settings, and gives the text of its pages."""
    def make(**settings):
        saved = admin_client.get("/api/agendas/preferences").json()
        res = admin_client.put("/api/agendas/preferences", json={**saved, **settings})
        assert res.status_code == 200, res.text
        agenda = make_agenda(admin_client, "Repair the bridge", "Mow the park")
        first = agenda["items"][0]
        res = admin_client.patch(f"/api/agendas/{agenda['id']}/items/{first['id']}", json={"presenter": "Robin Clerk"})
        assert res.status_code == 200, res.text
        return _pages(admin_client, agenda, "packet")

    return make


def test_each_item_has_a_cover_sheet_unless_the_city_turns_them_off(packet):
    with_covers = packet(include_item_cover_sheets=True)
    assert [("AGENDA ITEM 1" in p, "AGENDA ITEM 2" in p) for p in with_covers] == [(False, False), (True, False), (False, True)]
    assert "Robin Clerk" in with_covers[1]
    without = packet(include_item_cover_sheets=False)
    assert len(without) == 1 and "Repair the bridge" in without[0]


def test_pages_are_numbered_unless_the_city_turns_it_off(packet):
    numbered = packet(include_page_numbers=True, include_item_cover_sheets=True)
    assert all(f"Page {n} of 3" in text for n, text in enumerate(numbered, 1)), numbered
    assert not any("Page 1 of" in text for text in packet(include_page_numbers=False, include_item_cover_sheets=True))


def test_only_approved_minutes_carry_the_clerks_attestation(admin_client):
    agenda = make_agenda(admin_client, "Repair the bridge")
    draft = " ".join(_pages(admin_client, agenda, "minutes"))
    assert "DRAFT" in draft and "Attestation" not in draft
    patch_agenda(admin_client, agenda["id"], meeting_date=HELD, minutes_status="approved")
    approved = " ".join(_pages(admin_client, agenda, "minutes"))
    assert "DRAFT" not in approved and "Official Clerk Attestation" in approved and f"Meeting ID #{agenda['id']}" in approved


@pytest.mark.parametrize("recorded", [{}, {"minutes_attendance": "Present: Lee."}, {"minutes_notes": "A work session. No votes."}])
def test_a_clerk_attests_only_to_minutes_that_record_something(recorded):
    agenda = {"id": 7, "title": "Work Session", "meeting_date": "2027-03-01", "items": [], **recorded}
    from app.modules.agendas.agenda_pdf.packet_and_minutes import build_minutes_pdf

    text = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(build_minutes_pdf(agenda, lambda _key: b""))).pages)
    assert "No agenda items were recorded." in text and "Meeting ID #7" in text and "/agendas/7" in text
    for words in ("Official Clerk Attestation", "Attested by Municipal Clerk"):
        assert (words in text) is bool(recorded), words
