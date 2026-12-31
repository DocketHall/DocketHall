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


"""What the assistant finds when staff ask it about permits and licences, and what the screens list beside it."""

import io

import pytest

from tests.support.assistant import done, plain, refused, sql, staff
from tests.support.payments import ok

pytestmark = pytest.mark.usefixtures("api_client")


def add_permit(number, kind="Fence", address="1 Elm St", applicant="Pat", status="submitted"):
    return sql("INSERT INTO permits (permit_number, permit_type_name, property_address, applicant_name, status) "
               "VALUES (%s, %s, %s, %s, %s) RETURNING id", number, kind, address, applicant, status)[0][0]


def numbers(key="permits", field="permit_number", tool="list_permits", **args):
    return [plain(r[field]) for r in done(tool, **args)[key]]


def screen(client, path, field, **params):
    return [r[field] for r in ok(client.get(f"/api/permits{path}", params=params))]


def test_permits_are_found_by_address_number_type_and_status():
    add_permit("PRM-1", "Fence", "1 Elm St", "Zoe")
    add_permit("PRM-2", "Deck", "2 Oak St", status="issued")
    assert numbers() == ["PRM-2", "PRM-1"]
    assert numbers(query="oak") == numbers(query="prm-2") == numbers(query="deck") == numbers(status="Issued") == ["PRM-2"]
    assert numbers(query="Zoe") == numbers(query="oak", status="submitted") == []


def test_an_application_that_was_not_sent_is_off_the_staff_list_and_public_lookup(admin_client, anon_client):
    add_permit("PRM-1", status="draft")
    add_permit("PRM-2")
    assert screen(admin_client, "", "permit_number") == ["PRM-2"]
    assert screen(anon_client, "/public/lookup", "permit_number", q="Elm") == ["PRM-2"]
    add_permit("PRM-3", address="3 Oak St")
    assert screen(anon_client, "/public/lookup", "permit_number", q="st 3 oak") == ["PRM-3"]
    assert screen(admin_client, "/link-candidates", "permit_number", q="fence oak") == ["PRM-3"]
    sql("DELETE FROM permits WHERE permit_number = 'PRM-3'")
    assert numbers() == numbers(query="Elm") == ["PRM-2"] and numbers(query="PRM-1") == []
    assert numbers(status="draft") == numbers(query="Elm", status="Draft") == ["PRM-1"]


def test_a_permit_is_found_by_its_number_in_any_case():
    pid = add_permit("PRM-1a")
    add_permit("PRM-1")
    sql("INSERT INTO permit_documents (permit_id, filename, object_key, is_superseded, revision_round) "
        "VALUES (%s, 'old.pdf', 'a', TRUE, 1), (%s, 'new.pdf', 'b', FALSE, 2)", pid, pid)
    found = done("get_permit_details", permit_number=" prm-1A ")["permit"]
    assert found["permit_number"] == "PRM-1a"
    assert [(d["is_superseded"], d["revision_round"]) for d in found["documents"]] == [(True, 1), (False, 2)]
    assert "not found" in refused("get_permit_details", permit_number="PRM-")
    assert done("update_permit_status", permit_number="prm-1A", status="under_review")["permit_number"] == "PRM-1a"


@pytest.fixture()
def stored(admin_client, monkeypatch):
    """Document reading is on, and each stored file holds its own key."""
    from app import storage

    class File(io.BytesIO):
        def release_conn(self):
            pass

    class Client:
        def get_object(self, _bucket, key):
            return File(key.encode())

    ok(admin_client.patch("/api/modules/admin/ai_assistant", json={"enabled": True, "features": {"permit_document_reading": True}}))
    monkeypatch.setattr(storage, "get_storage_client", Client)


def add_document(permit, name, superseded=False):
    return sql("INSERT INTO permit_documents (permit_id, filename, object_key, is_superseded) VALUES (%s, %s, %s, %s) RETURNING id",
               permit, name, f"text of {name}", superseded)[0][0]


@pytest.mark.usefixtures("stored")
def test_replaced_documents_are_read_only_when_asked_for():
    mine, other = add_permit("PRM-1"), add_permit("PRM-2")
    old = add_document(mine, "old.txt", superseded=True)
    add_document(mine, "new.txt")
    theirs = add_document(other, "theirs.txt")

    def read(**args):
        return done("read_permit_document", permit_number="prm-1", **args)["documents"]

    (new,) = read()
    assert plain(new["filename"]) == "new.txt" and "text of new.txt" in new["text"] and new["is_superseded"] is False
    (replaced,) = read(document_id=old)
    assert plain(replaced["filename"]) == "old.txt" and replaced["is_superseded"] is True
    assert read(document_id=theirs) == []
    assert "not found" in refused("read_permit_document", permit_number="PRM-3")


@pytest.mark.usefixtures("stored")
def test_only_the_first_documents_of_a_permit_are_read():
    permit = add_permit("PRM-1")
    for n in range(10):
        add_document(permit, f"{n}.txt")
    read = done("read_permit_document", permit_number="PRM-1")["documents"]
    assert [plain(d["filename"]) for d in read] == [f"{n}.txt" for n in range(8)]


def test_inspections_are_found_by_permit_and_result(admin_client):
    first, second = add_permit("PRM-1"), add_permit("PRM-2")
    for permit, kind, when, result in (
        (first, "Footing", "2027-05-02", "scheduled"), (first, "Final", None, "scheduled"),
        (second, "Framing", "2027-05-01", "scheduled"), (second, "Site", "2027-04-01", "failed"),
    ):
        sql("INSERT INTO permit_inspections (permit_id, inspection_type, scheduled_date, inspector, result) VALUES (%s, %s, %s, 'Lee', %s)",
            permit, kind, when, result)

    def found(**args):
        return [plain(i["scheduled_date"]) for i in done("list_inspections", **args)["inspections"]]

    assert found() == ["2027-04-01", "2027-05-01", "", "2027-05-02"]
    assert found(permit_number="prm-1") == ["", "2027-05-02"]
    assert found(permit_number="PRM-2", result="Failed") == ["2027-04-01"]
    # The queue is in the order of the visits, with those that have no date last.
    assert screen(admin_client, "/inspections/queue", "inspection_type") == ["Framing", "Footing", "Final"]
    assert screen(admin_client, "/inspections/queue", "inspection_type", result="failed", inspector="lee") == ["Site"]
    assert screen(admin_client, "/inspections/queue", "inspection_type", inspector="Kim") == []


def test_parcels_are_found_by_number_address_and_owner(admin_client):
    sql("INSERT INTO permit_parcels (parcel_id, address, building_name, owner_name, notes) "
        "VALUES ('B-1', '1 Elm St', 'Mill', 'Pat', 'Dog'), ('A-2', '2 Oak St', '', 'Lee', '')")

    def found(**args):
        return numbers("parcels", "parcel_id", "list_parcels", **args)

    assert found() == ["A-2", "B-1"]
    assert found(search="b-1") == found(search="elm") == found(search="pat") == ["B-1"]
    assert found(search="Dog") == []
    assert screen(admin_client, "/parcels", "parcel_id") == ["A-2", "B-1"]
    assert screen(admin_client, "/parcels", "parcel_id", q="mill") == screen(admin_client, "/parcels", "parcel_id", q="pat") == ["B-1"]


def test_contractors_are_found_by_name_number_type_and_status(admin_client):
    sql("INSERT INTO contractor_licenses (license_number, business_name, license_type, contact_name, status) "
        "VALUES ('L-1', 'Zephyr', 'Plumbing', 'Kim', 'active'), ('L-2', 'Acme', 'Electrical', 'Lee', 'pending')")

    def found(**args):
        return numbers("contractors", "license_number", "list_contractor_licenses", **args)

    assert found() == ["L-2", "L-1"]
    assert found(query="zeph") == found(query="l-1") == found(query="plumb") == found(status="Active") == ["L-1"]
    assert found(query="zeph", status="pending") == []
    assert screen(admin_client, "/contractors", "license_number") == ["L-2", "L-1"]
    assert screen(admin_client, "/contractors", "license_number", q="kim", status="Active") == ["L-1"]


def test_compliance_programs_are_found_by_each_word(admin_client):
    sql("INSERT INTO recurring_compliance_programs "
        "(program_type, property_address, owner_name, local_agent_name, next_inspection_date, status, notes) "
        "VALUES ('Rental Housing', '1 Elm St', 'Pat', 'Kim', NULL, 'active', repeat('n', 400)), "
        "('Fire Inspection', '2 Oak St', 'Pat', '', '2027-06-01', 'suspended', ''), "
        "('Rental Housing', '3 Oak St', 'Lee', '', '2027-05-01', 'active', '')")

    def found(**args):
        return numbers("compliance_programs", "property_address", "list_compliance_programs", **args)

    assert found() == ["3 Oak St", "2 Oak St", "1 Elm St"]
    assert found(query="oak pat") == found(status="Suspended") == found(program_type="fire") == ["2 Oak St"]
    assert found(query="rental", status="active") == ["3 Oak St", "1 Elm St"]
    assert [len(plain(p["notes"])) for p in done("list_compliance_programs", query="elm")["compliance_programs"]] == [300]
    path = "/compliance-programs"
    assert screen(admin_client, path, "property_address") == ["3 Oak St", "2 Oak St", "1 Elm St"]
    assert screen(admin_client, path, "property_address", q="kim") == ["1 Elm St"]
    assert screen(admin_client, path, "property_address", program_type="Fire Inspection", status="Suspended") == ["2 Oak St"]


def test_the_lists_are_short():
    sql("INSERT INTO permits (permit_number) SELECT 'P-' || n FROM generate_series(1, 25) n")
    sql("INSERT INTO permit_inspections (permit_id, inspection_type) SELECT id, 'Final' FROM permits")
    sql("INSERT INTO contractor_licenses (license_number, business_name) SELECT 'L-' || n, 'B' FROM generate_series(1, 25) n")
    sql("INSERT INTO recurring_compliance_programs (property_address) SELECT n || ' Elm' FROM generate_series(1, 25) n")
    for tool, key, count in (
        ("list_permits", "permits", 12), ("list_inspections", "inspections", 20),
        ("list_contractor_licenses", "contractors", 20), ("list_compliance_programs", "compliance_programs", 20),
    ):
        assert len(done(tool)[key]) == count, tool


@pytest.mark.parametrize(("tool", "args"), [
    ("list_permits", {}), ("get_permit_details", {"permit_number": "PRM-1"}), ("list_inspections", {}), ("list_parcels", {}),
    ("list_contractor_licenses", {}), ("list_compliance_programs", {}),
])
def test_someone_who_may_only_apply_for_permits_is_told_nothing(tool, args):
    add_permit("PRM-1", applicant="Zoe")
    assert "Insufficient permissions" in refused(tool, staff("permits.submit"), **args)


def test_the_date_each_application_was_sent_in_is_given_and_can_order_them():
    first, second = add_permit("PRM-1"), add_permit("PRM-2")
    for permit, day in ((first, "2026-03-09 18:00+00"), (second, "2026-01-05 18:00+00")):
        sql("INSERT INTO permit_activity_log (permit_id, action, created_at) VALUES (%s, 'Submitted', %s)", permit, day)
    assert numbers(oldest_first=True) == ["PRM-2", "PRM-1"]
    assert [p["submitted_on"] for p in done("list_permits")["permits"]] == ["2026-01-05", "2026-03-09"]
    assert done("get_permit_details", permit_number="PRM-1")["permit"]["submitted_on"] == "2026-03-09"


def test_read_permit_document_tool_refuses_when_document_reading_is_disabled(monkeypatch):
    from app.modules.permits import handlers

    add_permit("PRM-1")
    monkeypatch.setattr(handlers, "document_reading_off", lambda: "Permit attachment reading is disabled")
    result, error = handlers.read_permit_document_tool({"permit_number": "PRM-1"})
    assert error is None
    assert result == {"ok": False, "error": "Permit attachment reading is disabled"}
