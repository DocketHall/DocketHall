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


"""What the public sees of an agenda leaves out drafts and files the clerk took back."""

import pytest
from tests.features.documents.test_accessible_versions import tagged_pdf
from tests.support.agendas import COMING, finalize, make_agenda
from tests.support.payments import ok, sql
from tests.support.questions import agree


def web_version(kind, number):
    sql("INSERT INTO accessible_html_companions (source_type, source_id, title, html_content, status, source_sha256, published_at) "
        "VALUES (%s, %s, 'Web version', '<p>Text</p>', 'approved', 'x', now())", kind, number)


def web_status(client, kind, number):
    return client.get(f"/api/pdf/public/companions/{kind}/{number}?format=json").status_code


def upload_packet(admin, agenda):
    ok(admin.put("/api/pdf/settings", json={"publish_policy": "advisory", "remediation_sla_days": 5}))
    res = admin.post(f"/api/agendas/{agenda['id']}/packet-pdf", files={"file": ("p.pdf", tagged_pdf("<p>Packet</p>"), "application/pdf")})
    assert res.status_code < 300, res.text


def test_an_uploaded_packet_withdraws_the_web_versions_of_attachments(admin_client, anon_client):
    agenda = make_agenda(admin_client, "Paving")
    document = sql(
        "INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
        "VALUES (%s, 1, 'Bid', 'bid.pdf', 'application/pdf', 1, 'x', 'bid.pdf') RETURNING id", agenda["items"][0]["id"])[0]
    web_version("agenda_document", document)
    finalize(admin_client, agenda["id"])
    assert web_status(anon_client, "agenda_document", document) == 200
    sql("UPDATE agendas SET uploaded_packet_key = 'packet.pdf' WHERE id = %s", agenda["id"])
    assert web_status(anon_client, "agenda_document", document) == 404


def test_removing_the_uploaded_packet_withdraws_its_web_version(admin_client, anon_client):
    agenda = make_agenda(admin_client, "Paving")
    upload_packet(admin_client, agenda)
    web_version("agenda_packet", agenda["id"])
    finalize(admin_client, agenda["id"])
    assert web_status(anon_client, "agenda_packet", agenda["id"]) == 200
    sql("UPDATE agendas SET uploaded_packet_key = '' WHERE id = %s", agenda["id"])
    assert web_status(anon_client, "agenda_packet", agenda["id"]) == 404


def test_an_item_moved_to_a_draft_agenda_does_not_show_its_new_title(admin_client, anon_client):
    published, draft = make_agenda(admin_client, "Old title", meeting_date=COMING), make_agenda(admin_client, "Other")
    item = published["items"][0]["id"]
    finalize(admin_client, published["id"])
    ok(anon_client.post(f"/api/agendas/public/{published['id']}/speakers", json={
        "speaker_name": "Al", "agenda_item_id": item, "email": "al@example.com"}), 201)
    sql("INSERT INTO agenda_public_comments (agenda_id, agenda_item_id, author_name, body, status) "
        "VALUES (%s, %s, 'Al', 'I agree', 'approved')", published["id"], item)
    sql("UPDATE agenda_items SET agenda_id = %s, title = 'Unannounced sale' WHERE id = %s", draft["id"], item)
    for path in ("", "/speakers", "/live-board"):
        res = anon_client.get(f"/api/agendas/public/{published['id']}{path}")
        assert res.status_code == 200 and "Unannounced sale" not in res.text


@pytest.mark.parametrize("finalized", [False, True])
def test_an_archived_item_is_public_only_once_its_agenda_is_final(admin_client, anon_client, finalized):
    agenda = make_agenda(admin_client, "Land purchase")
    if finalized:
        finalize(admin_client, agenda["id"])
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/archive-to-records"
    assert (agree(admin_client, "POST", url, json={"is_public": True}).status_code < 300) == finalized
    assert agree(admin_client, "POST", url, json={}).status_code < 300
    assert ("Land purchase" in anon_client.get("/api/records/public").text) == finalized
