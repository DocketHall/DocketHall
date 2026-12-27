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

"""The finished packet and minutes staff upload, and minutes sent to the next meeting, once an agenda is final."""

import io

import pytest
from pypdf import PdfWriter

from tests.support.agendas import HELD, finalize, make_agenda, patch_agenda
from tests.support.integrations import during, staff, stored
from tests.support.payments import ok, sql
from tests.support.questions import agree

FINALIZE = "UPDATE agendas SET status = 'Finalized Agendas', finalized_at = now() WHERE id = %s"
APPROVE = "UPDATE agendas SET minutes_status = 'approved' WHERE id = %s"


def _pdf():
    out, writer = io.BytesIO(), PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(out)
    return out.getvalue()


def send(client, agenda, kind):
    return agree(
        client, "POST", f"/api/agendas/{agenda}/{kind}-pdf",
        files={"file": ("a.pdf", _pdf(), "application/pdf")}, data={"override_reason": "A test"},
    )


def remove(client, agenda, kind):
    return agree(client, "DELETE", f"/api/agendas/{agenda}/{kind}-pdf")


def name_categories(admin, *names, final):
    ok(admin.put("/api/agendas/preferences", json={"categories": [{"name": n, "warn_on_leave": n == final} for n in names]}))


def finalize_as_adopted(admin, agenda):
    """Some cities have their own name for final agendas."""
    name_categories(admin, "In-Progress Agendas", "Adopted", final="Adopted")
    patch_agenda(admin, agenda, status="Adopted")


CLOSED = [("packet", finalize), ("packet", finalize_as_adopted), ("minutes", lambda admin, agenda: patch_agenda(admin, agenda, meeting_date=HELD, minutes_status="approved"))]


@pytest.fixture()
def clerk(api_client, monkeypatch):
    monkeypatch.setattr("app.pdf_accessibility.companions.enforce_pdf_upload_policy", lambda *_, **__: None)  # tested on its own
    return staff("agendas.manage")


@pytest.mark.parametrize("change", [send, remove])
@pytest.mark.parametrize(("kind", "close"), CLOSED, ids=["finalized", "city's own category", "approved minutes"])
def test_only_an_administrator_changes_the_file_of_a_closed_meeting(admin_client, clerk, kind, close, change):
    agenda = make_agenda(admin_client)["id"]
    ok(send(clerk, agenda, kind))
    close(admin_client, agenda)
    files = stored()
    refused = change(clerk, agenda, kind)
    assert refused.status_code == 409 and "administrator" in refused.json()["detail"]
    assert stored() == files
    ok(change(admin_client, agenda, kind))


@pytest.mark.parametrize("change", [send, remove])
@pytest.mark.parametrize(("kind", "close"), [("packet", FINALIZE), ("minutes", APPROVE)])
def test_a_meeting_closed_at_the_same_moment_keeps_its_file(admin_client, clerk, kind, close, change):
    agenda = make_agenda(admin_client)["id"]
    ok(send(clerk, agenda, kind))
    files = stored()
    [res] = during(close, (agenda,), lambda: change(clerk, agenda, kind))
    assert res.status_code == 409
    assert stored() == files
    assert sql(f"SELECT uploaded_{kind}_key FROM agendas WHERE id = %s", agenda)[0] in files


def pass_on(client, source, target):
    return client.post(f"/api/agendas/{source}/minutes/send-for-approval", json={"target_agenda_id": target})


@pytest.mark.parametrize("close", [finalize, finalize_as_adopted])
def test_minutes_are_not_added_to_a_final_agenda(admin_client, close):
    source, target = make_agenda(admin_client)["id"], make_agenda(admin_client)["id"]
    close(admin_client, target)
    assert pass_on(admin_client, source, target).status_code == 400
    assert sql("SELECT count(*) FROM agenda_items WHERE agenda_id = %s", target)[0] == 0


def test_minutes_are_not_added_to_an_agenda_finalized_while_they_are_prepared(admin_client, monkeypatch):
    from app.modules.agendas import minutes

    source, target = make_agenda(admin_client)["id"], make_agenda(admin_client)["id"]
    files = stored()
    monkeypatch.setattr(minutes, "get_or_render_minutes_bytes", lambda *_, **__: sql(FINALIZE, target) or _pdf())
    assert pass_on(admin_client, source, target).status_code == 400
    assert sql("SELECT count(*) FROM agenda_items WHERE agenda_id = %s", target)[0] == 0
    assert stored() == files


def test_minutes_that_cannot_be_attached_leave_nothing_behind(admin_client, monkeypatch):
    from app.modules.agendas import minutes

    source, target = make_agenda(admin_client)["id"], make_agenda(admin_client)["id"]
    monkeypatch.setattr(minutes, "get_or_render_minutes_bytes", lambda *_, **__: _pdf())
    files = stored()
    sql("CREATE SCHEMA broken")
    sql("CREATE FUNCTION broken.fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE 'disk full'; END $$")
    sql("CREATE TRIGGER broken BEFORE INSERT ON agenda_documents FOR EACH ROW EXECUTE FUNCTION broken.fail()")
    with pytest.raises(Exception, match="disk full"):
        pass_on(admin_client, source, target)
    assert sql("SELECT count(*) FROM agenda_items WHERE agenda_id = %s", target)[0] == 0
    assert stored() == files
