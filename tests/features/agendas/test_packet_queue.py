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

"""The PDFs of a published agenda are made in the background, and tried again until they are stored."""

from fastapi import HTTPException
import pytest

from app import background
from app.modules.agendas import packet_queue, packets
from tests.support.agendas import finalize, make_agenda, patch_agenda
from tests.support.payments import sql


@pytest.fixture
def published(admin_client):
    sql("DELETE FROM agenda_packet_queue")
    agenda = make_agenda(admin_client, "Contract")
    finalize(admin_client, agenda["id"])
    yield agenda["id"]
    sql("DELETE FROM agenda_packet_queue")


def _waiting(agenda_id):
    return sql("SELECT attempts, next_attempt_at > now() FROM agenda_packet_queue WHERE agenda_id = %s", agenda_id)


def _due():
    sql("UPDATE agenda_packet_queue SET next_attempt_at = now()")


def _fail(monkeypatch, error):
    def broken(_agenda_id):
        raise error

    monkeypatch.setattr(packets, "make_agenda_pdfs", broken)


def _bell(client):
    return [i for i in client.get("/api/notifications/pending").json()["items"] if i["key"].startswith("agenda-packet-")]


def test_publishing_queues_the_packet_and_the_background_loop_makes_it(published, api_client, monkeypatch):
    assert _waiting(published) == (0, False)
    background.run_queue_jobs_for_all_tenants()
    assert _waiting(published) is None
    monkeypatch.setattr(packets, "build_agenda_packet_pdf", lambda *_a, **_k: pytest.fail("Made again"))
    assert api_client.get(f"/api/agendas/public/{published}/packet.pdf").content.startswith(b"%PDF-")


def test_a_draft_is_not_queued(admin_client):
    draft = make_agenda(admin_client, "Contract")
    patch_agenda(admin_client, draft["id"], title="Renamed")
    assert _waiting(draft["id"]) is None


def test_a_failed_packet_waits_and_is_tried_again(published, monkeypatch):
    with monkeypatch.context() as broken:
        _fail(broken, RuntimeError("storage is down"))
        assert packets.make_waiting_packets() == 0
    assert _waiting(published) == (1, True)
    assert packets.make_waiting_packets() == 0  # Not yet its turn.
    _due()
    assert packets.make_waiting_packets() == 1
    assert _waiting(published) is None


def test_a_packet_that_cannot_be_stored_stays_in_the_queue(published, monkeypatch):
    def full(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(packets, "staged_object", full)
    assert packets.make_waiting_packets() == 0
    assert _waiting(published) == (1, True)


def test_waiting_for_a_busy_server_does_not_use_up_the_tries(published, monkeypatch):
    _fail(monkeypatch, HTTPException(status_code=503, detail="busy"))
    packets.make_waiting_packets()
    assert _waiting(published) == (0, True)


def test_staff_are_told_when_the_tries_run_out(published, admin_client, monkeypatch):
    with monkeypatch.context() as broken:
        _fail(broken, RuntimeError("too large"))
        for _ in range(packet_queue.MAX_ATTEMPTS):
            assert _bell(admin_client) == []
            _due()
            packets.make_waiting_packets()
    assert [i["route"] for i in _bell(admin_client)] == [f"#agendas/{published}"]
    _due()
    assert packets.make_waiting_packets() == 0  # Given up.
    # Opening it makes it after all, and the notice goes away.
    assert admin_client.get(f"/api/agendas/{published}/packet.pdf").status_code == 200
    assert _bell(admin_client) == []


def test_staff_are_told_about_a_packet_that_stops_the_server_every_time(published, admin_client):
    for _ in range(packet_queue.MAX_ATTEMPTS):
        assert packet_queue._claim()["agenda_id"] == published  # The process ends here, so nothing else is saved.
        assert _bell(admin_client) == []
        _due()
    assert packet_queue._claim() is None
    assert len(_bell(admin_client)) == 1


def test_a_packet_being_made_is_not_started_twice(published):
    assert packet_queue._claim()["agenda_id"] == published
    assert packet_queue._claim() is None


def test_an_agenda_published_again_meanwhile_is_made_again(published):
    from app.db import pool

    def publish_again(agenda_id):
        if not again:
            again.append(agenda_id)
            with pool.connection() as conn:
                packet_queue.add(conn, agenda_id)

    again = []
    assert packet_queue.make_waiting(publish_again) == 2
    assert _waiting(published) is None


def test_a_person_who_opens_a_packet_too_early_gets_a_page_to_read(published, api_client, monkeypatch):
    def busy(*_args, **_kwargs):
        raise HTTPException(status_code=503, detail="busy", headers={"Retry-After": "10"})

    monkeypatch.setattr(packets, "_get_or_render_packet_bytes", busy)
    path = f"/api/agendas/public/{published}/packet.pdf"
    page = api_client.get(path, headers={"accept": "text/html"})
    assert (page.status_code, page.headers["retry-after"]) == (503, "10")
    assert "being prepared" in page.text
    assert api_client.get(path, headers={"accept": "application/pdf"}).json()["detail"] == "busy"


def test_only_a_packet_that_was_given_up_is_in_action_items(admin_client, published):
    key = f"agenda-packet-{published}"
    last = packet_queue.MAX_ATTEMPTS
    for attempts, wait, listed in ((last - 1, "-1 minute", False), (last, "-1 minute", True), (last, "1 hour", False)):
        sql("UPDATE agenda_packet_queue SET attempts = %s, next_attempt_at = now() + %s::interval WHERE agenda_id = %s", attempts, wait, published)
        items = admin_client.get("/api/notifications/pending").json()["items"]
        assert (key in [item["key"] for item in items]) is listed, (attempts, wait)
