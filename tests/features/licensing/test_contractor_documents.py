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

from tests.support.payments import ok
from tests.support.permits import PDF, make_contractor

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
    ok(admin_client.delete(f"{URL}/{first}/documents/{document}"))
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
