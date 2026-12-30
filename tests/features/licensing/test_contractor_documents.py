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
"""Bills for licenses, registrations and inspections that are up for renewal."""

"""A contractor's certificate of insurance follows that contractor's own documents."""

from tests.support.payments import clerk, make_permit, ok
from tests.support.permits import PDF, make_contractor
from tests.support.questions import agree

URL = "/api/permits/contractors"


def upload(admin, contractor, name, category="Certificate of Insurance"):
    return ok(admin.post(f"{URL}/{contractor}/documents", data={"doc_category": category},
                         files={"file": (name, PDF, "application/pdf")}), 201)


def certificates(admin):
    return {c["id"]: c["coi_filename"] for c in ok(admin.get(URL))}


def test_each_contractor_keeps_its_own_certificate(admin_client):
    first = make_contractor(admin_client)["id"]
    second = make_contractor(admin_client)["id"]
    document = upload(admin_client, first, "first.pdf")["documents"][0]["id"]
    upload(admin_client, second, "second.pdf")
    assert certificates(admin_client) == {first: "first.pdf", second: "second.pdf"}
    ok(agree(admin_client, "DELETE", f"{URL}/{first}/documents/{document}"))
    assert certificates(admin_client) == {first: "", second: "second.pdf"}


def test_another_kind_of_document_does_not_become_the_certificate(admin_client):
    contractor = make_contractor(admin_client)["id"]
    upload(admin_client, contractor, "coi.pdf")
    after = upload(admin_client, contractor, "bond.pdf", "Surety Bond")
    assert after["coi_filename"] == "coi.pdf"


def test_a_replacement_is_numbered_as_the_next_revision(admin_client):
    contractor = make_contractor(admin_client)["id"]
    upload(admin_client, contractor, "v1.pdf")
    after = upload(admin_client, contractor, "v2.pdf")
    assert [d["revision_round"] for d in after["documents"]] == [1, 2]


def test_permit_staff_open_only_the_certificate_of_a_contractor_on_a_permit(admin_client, applicant_client):
    named, other = (make_contractor(admin_client)["id"] for _ in range(2))
    for contractor in (named, other):
        upload(admin_client, contractor, "coi.pdf")
    make_permit(admin_client, applicant_client, contractor_id=named)

    def opened(client):
        return [client.get(f"{URL}/{contractor}/coi/download").status_code for contractor in (named, other)]

    assert opened(clerk("permits.manage")) == [200, 404]
    assert opened(clerk("permits.manage", "licensing.manage")) == [200, 200]


def test_a_file_is_opened_and_changed_only_through_its_own_contractor(admin_client):
    mine, other = (make_contractor(admin_client)["id"] for _ in range(2))
    upload(admin_client, mine, "bond.pdf", "Surety Bond")
    documents = upload(admin_client, mine, "coi.pdf")["documents"]
    for document in documents:
        opened = admin_client.get(f"{URL}/{mine}/documents/{document['id']}/download")
        assert opened.status_code == 200 and document["filename"] in opened.headers["content-disposition"]
        assert admin_client.get(f"{URL}/{other}/documents/{document['id']}/download").status_code == 404
        assert admin_client.patch(f"{URL}/{other}/documents/{document['id']}/supersede").status_code == 404
    [listed] = [c for c in ok(admin_client.get(URL)) if c["id"] == mine]
    assert [d["is_superseded"] for d in listed["documents"]] == [False, False]
