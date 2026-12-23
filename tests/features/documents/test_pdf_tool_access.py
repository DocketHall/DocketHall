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


"""The PDF tools and the bell show a stored document only to staff who may open it in its own module."""

import pytest
from tests.features.documents.test_accessible_versions import tagged_pdf
from tests.support.agendas import make_agenda
from tests.support.payments import clerk, ok, sql


@pytest.fixture()
def private_files(admin_client):
    """A private record's file and a draft agenda's attachment, as (source type, id)."""
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "advisory", "remediation_sla_days": 5}))
    pdf = {"file": ("settlement.pdf", tagged_pdf("<p>Settlement terms</p>"), "application/pdf")}
    record = ok(admin_client.post("/api/records", json={"title": "Settlement", "category": "Contract", "is_public": False}), 201)["id"]
    assert admin_client.post(f"/api/records/{record}/files", files=pdf).status_code < 300
    agenda = make_agenda(admin_client, "Land purchase")
    item = agenda["items"][0]["id"]
    assert admin_client.post(f"/api/agendas/{agenda["id"]}/items/{item}/documents", files=pdf, data={"title": "Offer"}).status_code < 300
    return {
        "record": sql("SELECT max(id) FROM repository_files")[0],
        "agenda_document": sql("SELECT max(id) FROM agenda_documents")[0],
    }


def test_managing_settings_does_not_open_other_departments_documents(private_files):
    client = clerk("settings.manage")
    assert ok(client.get("/api/pdf/audit?module=all"))["items"] == []
    for kind, number in private_files.items():
        for view in ("file", "original", "html"):
            assert client.get(f"/api/pdf/audit/{kind}/{number}/{view}").status_code == 403
        assert client.get(f"/api/pdf/companions/{kind}/{number}").status_code == 403
        assert client.post("/api/pdf/audit/remediate", json={"source_type": kind, "source_id": number}).status_code == 403


def test_the_audit_covers_the_documents_a_person_already_manages(private_files):
    client = clerk("settings.manage", "records.manage")
    assert [i["source_type"] for i in ok(client.get("/api/pdf/audit?module=all"))["items"]] == ["record"]
    assert client.get(f"/api/pdf/audit/record/{private_files['record']}/file").status_code == 200
    assert client.get(f"/api/pdf/audit/agenda_document/{private_files['agenda_document']}/file").status_code == 403


def test_the_bell_names_a_changed_document_only_to_its_own_staff(admin_client):
    sql("INSERT INTO accessible_html_companions (source_type, source_id, title, html_content, status) "
        "VALUES ('record', 1, 'Smith settlement', 'x', 'stale')")
    assert "Smith settlement" not in clerk("agendas.manage").get("/api/notifications/pending").text
    assert "Smith settlement" in admin_client.get("/api/notifications/pending").text
