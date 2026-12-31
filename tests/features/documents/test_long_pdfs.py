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

"""Long PDFs are made in a process of their own, so one that runs out of memory cannot stop the site."""

import subprocess

from fastapi import HTTPException
import pytest

from app.processes import render_limits
from app.pdf import typesetting
from tests.support.agendas import finalize, make_agenda

LONG = "<html lang='en'><title>Long</title><body>" + "<p>The council will consider the contract.</p>" * 6000 + "</body></html>"


def _dies(*args, **kwargs):
    return subprocess.CompletedProcess(args, returncode=-9, stdout=b"", stderr=b"")


def test_a_long_document_is_made_in_another_process(monkeypatch):
    monkeypatch.setattr(typesetting, "_typeset", lambda _: pytest.fail("Made in the web server's own process"))
    assert typesetting.typeset(LONG).startswith(b"%PDF-")


@pytest.mark.parametrize(("html", "apart"), [
    ("<p>" * (typesetting.MANY_HTML_TAGS - 1), False),
    ("<p>" * typesetting.MANY_HTML_TAGS, True),  # short, but every empty cell of a table takes time too
    ("x" * (typesetting.LONG_HTML_CHARS - 1), False),
    ("x" * typesetting.LONG_HTML_CHARS, True),
])
def test_long_text_or_many_parts_are_typeset_in_another_process(monkeypatch, html, apart):
    monkeypatch.setattr(typesetting, "_typeset", lambda _: b"here")
    monkeypatch.setattr(typesetting.subprocess, "run", lambda args, **_: subprocess.CompletedProcess(args, 0, b"%PDF-apart", b""))
    assert typesetting.typeset(html) == (b"%PDF-apart" if apart else b"here")


def test_the_other_process_gets_no_passwords(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    given = {}
    monkeypatch.setattr(typesetting.subprocess, "run", lambda *a, **k: given.update(k) or _dies())
    with pytest.raises(render_limits.RenderFailed):
        typesetting.typeset(LONG)
    assert "secret" not in str(given["env"])


def test_running_out_of_memory_is_reported_as_busy_and_then_left_alone(monkeypatch):
    monkeypatch.setattr(typesetting.subprocess, "run", _dies)
    gate = render_limits.RenderGate()
    for _ in range(2):
        with pytest.raises(HTTPException) as caught:
            gate.run("packet", lambda: typesetting.typeset(LONG), public=True)
        assert caught.value.status_code == 503
        assert int(caught.value.headers["Retry-After"]) > 0


def test_waiting_for_another_long_document_is_not_a_failure(monkeypatch):
    monkeypatch.setattr(typesetting, "_WAIT_SECONDS", 0)
    gate = render_limits.RenderGate()
    with typesetting._one_at_a_time, pytest.raises(HTTPException) as caught:
        gate.run("packet", lambda: typesetting.typeset(LONG), public=True)
    assert caught.value.status_code == 503
    assert gate.run("packet", lambda: b"made", public=True) == b"made"


def test_a_long_packet_is_made_once_and_then_read_from_storage(admin_client, api_client, monkeypatch):
    agenda = make_agenda(admin_client, "Contract")
    path = f"/api/agendas/{agenda['id']}"
    res = admin_client.post(f"{path}/items/{agenda['items'][0]['id']}/text-documents", json={"title": "Report", "content": "The contract. " * 14000})
    assert res.status_code == 201, res.text
    finalize(admin_client, agenda["id"])
    first = api_client.get(f"/api/agendas/public/{agenda['id']}/packet.pdf")
    assert first.status_code == 200, first.text[:300]
    assert first.content.startswith(b"%PDF-")
    monkeypatch.setattr(typesetting, "typeset", lambda _: pytest.fail("Made twice"))
    again = api_client.get(f"/api/agendas/public/{agenda['id']}/packet.pdf")
    assert again.content == first.content
