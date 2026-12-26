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

"""Residents see how large a meeting's PDFs are before they open one."""
import pytest

from app.modules.agendas import packets
from tests.features.agendas.test_uploaded_agenda_files import remove, send
from tests.support.agendas import HELD, finalize, make_agenda, patch_agenda
from tests.support.payments import ok, sql


@pytest.fixture
def published(admin_client):
    agenda = make_agenda(admin_client, "Contract")["id"]
    finalize(admin_client, agenda)
    return agenda


def sizes(client, agenda):
    return next(a["pdf_sizes"] for a in ok(client.get("/api/agendas/public"))["items"] if a["id"] == agenda)


def public_pdf(client, agenda, name):
    return len(client.get(f"/api/agendas/public/{agenda}/{name}").content)


def test_the_list_gives_the_size_of_each_pdf_once_it_is_made(published, api_client):
    assert sizes(api_client, published) == {}
    packets.make_waiting_packets()
    assert sizes(api_client, published) == {
        "summary": public_pdf(api_client, published, "packet.pdf?summary=1"),
        "packet": public_pdf(api_client, published, "packet.pdf"),
    }


def test_the_size_of_the_minutes_is_given_once_they_are_approved(published, admin_client, api_client):
    packets.make_waiting_packets()
    patch_agenda(admin_client, published, meeting_date=HELD, minutes_status="approved")
    size = public_pdf(api_client, published, "minutes.pdf")
    assert sizes(api_client, published)["minutes"] == size


def test_opening_a_pdf_notes_a_size_that_was_missing_or_wrong(published, api_client):
    packets.make_waiting_packets()
    sql("DELETE FROM agenda_pdf_sizes WHERE kind = 'summary'")
    sql("UPDATE agenda_pdf_sizes SET size_bytes = 1 WHERE kind = 'packet'")
    expected = {"summary": public_pdf(api_client, published, "packet.pdf?summary=1"), "packet": public_pdf(api_client, published, "packet.pdf")}
    assert sizes(api_client, published) == expected


def test_an_uploaded_packet_has_its_own_size_until_it_is_removed(published, admin_client, api_client):
    ok(send(admin_client, published, "packet"))
    assert sizes(api_client, published)["packet"] == public_pdf(api_client, published, "packet.pdf")
    ok(remove(admin_client, published, "packet"))
    assert "packet" not in sizes(api_client, published)
