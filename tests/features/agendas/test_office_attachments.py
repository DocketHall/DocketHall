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

"""Word, Excel and PowerPoint files attached to agenda and backlog items are read and checked as they arrive."""
import io
import zipfile

import pytest
from pypdf import PdfReader

from tests.support import office
from tests.support.agendas import make_agenda
from tests.support.payments import ok
from tests.support.questions import agree

GOOD = {
    "plan.docx": office.word(),
    "plan.xlsx": office.workbook(),
    "plan.pptx": office.deck([office.slide("Goals")]),
}
NOT_ACCESSIBLE = {
    "plan.docx": office.word(title=""),
    "plan.xlsx": office.workbook(title=""),
    "plan.pptx": office.deck([office.slide("")]),
}


def agenda_item(admin):
    agenda = make_agenda(admin, "Park plan")
    return f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/documents"


def backlog_item(admin):
    made = ok(admin.post("/api/agendas/backlog", json={"title": "Park plan"}), 201)
    return f"/api/agendas/backlog/{max(i['id'] for i in made) if isinstance(made, list) else made['id']}/documents"


def council_proposal(admin):
    return f"/api/agendas/council/submissions/{ok(admin.post('/api/agendas/council/submissions', json={'title': 'Park plan'}), 201)['id']}/documents"


@pytest.fixture(params=[agenda_item, backlog_item])
def url(request, admin_client):
    return request.param(admin_client)


def send(client, url, name, data, *, reason=""):
    file = {"file": (name, data)}
    return agree(client, "POST", url, files=file, reason=reason) if reason else client.post(url, files=file)


@pytest.mark.parametrize("name", GOOD)
def test_a_file_that_passes_the_checks_is_attached(admin_client, url, name):
    ok(send(admin_client, url, name, GOOD[name]), 201)


@pytest.mark.parametrize("name", NOT_ACCESSIBLE)
def test_a_file_that_fails_the_checks_needs_a_reason(admin_client, url, name):
    refused = send(admin_client, url, name, NOT_ACCESSIBLE[name])
    assert refused.status_code == 409 and refused.json()["question"]["reason"]
    ok(send(admin_client, url, name, NOT_ACCESSIBLE[name], reason="Needed tonight"), 201)


def altered(data):
    """The same file with one byte of its largest part changed."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        part = max(zf.infolist(), key=lambda i: i.compress_size)
    at = part.header_offset + 30 + len(part.filename) + part.compress_size // 2
    return data[:at] + bytes([data[at] ^ 0xFF]) + data[at + 1:]


DAMAGE = {
    "not an archive": lambda data: b"PK\x03\x04not really",
    "cut short": lambda data: data[: len(data) // 2],
    "one byte changed": altered,
    "another kind of archive": lambda data: office.archive({"readme.txt": "hello"}),
}


@pytest.mark.parametrize("damage", DAMAGE)
@pytest.mark.parametrize("name", GOOD)
def test_a_damaged_file_is_refused_even_with_a_reason(admin_client, name, damage):
    refused = send(admin_client, agenda_item(admin_client), name, DAMAGE[damage](GOOD[name]), reason="Needed tonight")
    assert refused.status_code == 400 and "damaged" in refused.json()["detail"]


def test_a_presentation_with_a_broken_slide_is_refused(admin_client, url):
    refused = send(admin_client, url, "plan.pptx", office.deck([office.slide("Goals"), "<p:sld"]))
    assert refused.status_code == 400 and "damaged" in refused.json()["detail"]


MB = 1024 * 1024
TOO_LARGE = {
    "one part": {"ppt/media/film.mp4": bytes(10 * MB + 1)},
    "all parts together": {f"ppt/media/{n}.png": bytes(9 * MB) for n in range(3)},
    "the number of parts": {f"ppt/media/{n}.png": b"" for n in range(500)},
}


@pytest.mark.parametrize("extra", TOO_LARGE)
@pytest.mark.parametrize("place", [agenda_item, backlog_item, council_proposal])
def test_a_file_too_large_for_the_packet_is_refused_with_the_limit(admin_client, place, extra):
    large = office.deck([office.slide("Goals")], extra=TOO_LARGE[extra])
    refused = send(admin_client, place(admin_client), "plan.pptx", large, reason="Needed tonight")
    assert refused.status_code == 400
    for told in ("too large to show in the packet", "25 MB in all", "10 MB for one", "500 parts", "save it as a PDF"):
        assert told in refused.json()["detail"]


def test_a_large_file_that_fits_is_shown_in_the_packet(admin_client):
    url = agenda_item(admin_client)
    large = office.deck([office.slide("Goals")], extra={f"ppt/media/{n}.png": bytes(10 * MB) for n in range(2)})
    ok(send(admin_client, url, "plan.pptx", large), 201)
    packet = admin_client.get(f"{url.split('/items/')[0]}/packet.pdf")
    text = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(packet.content)).pages)
    assert "Slide 1: Goals" in text and "Unable to read" not in text


def test_the_packet_shows_slides_in_the_order_of_the_presentation(admin_client):
    url = agenda_item(admin_client)
    ok(send(admin_client, url, "plan.pptx", office.deck([office.slide("Costs"), office.slide("Goals")], order=[2, 1])), 201)
    packet = admin_client.get(f"{url.split('/items/')[0]}/packet.pdf")
    assert packet.status_code == 200, packet.text
    text = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(packet.content)).pages)
    assert text.index("Slide 1: Goals") < text.index("Slide 2: Costs")


def test_a_council_members_file_is_checked_without_stopping_other_requests(admin_client, monkeypatch):
    import threading

    from app.modules.agendas import helpers

    seen = {}
    real = helpers.is_readable_office_file

    def check(ext, data):
        import asyncio

        try:
            asyncio.get_running_loop()
            seen["in the event loop"] = True
        except RuntimeError:
            seen["in the event loop"] = False
        seen["thread"] = threading.current_thread().name
        return real(ext, data)

    monkeypatch.setattr(helpers, "is_readable_office_file", check)
    ok(send(admin_client, council_proposal(admin_client), "plan.docx", GOOD["plan.docx"]), 201)
    assert seen["in the event loop"] is False, seen


def test_millions_of_empty_elements_are_not_kept_in_memory():
    import tracemalloc

    from app.modules.agendas.office_files import is_readable_office_file

    data = office.archive({"word/document.xml": f"<a>{'<b/>' * 200_000}</a>"})
    tracemalloc.start()
    try:
        assert is_readable_office_file(".docx", data)
        assert tracemalloc.get_traced_memory()[1] < 5_000_000
    finally:
        tracemalloc.stop()
