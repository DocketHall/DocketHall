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


"""Staff changes leave an audit entry that says who changed what."""

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import PDF, make_contractor
from tests.support.questions import agree


def assert_logged(target_type, target_id, *actions):
    for action in actions:
        row = sql("SELECT actor_username, target_type, target_id, summary FROM core_audit_log WHERE action = %s ORDER BY id DESC", action)
        assert row, f"{action} was not logged"
        assert row[:3] == ("admin", target_type, str(target_id)) and row[3], (action, row)


def test_records(admin_client):
    url = "/api/records"
    record = ok(admin_client.post(url, json={"title": "Lease"}), 201)["id"]
    ok(admin_client.patch(f"{url}/{record}", json={"title": "New lease"}))
    ok(admin_client.post(f"{url}/{record}/files", files={"file": ("a.csv", "a,b", "text/csv")}), 201)
    file_id = sql("SELECT id FROM repository_files WHERE document_id = %s", record)[0]
    ok(agree(admin_client, "DELETE", f"{url}/{record}/files/{file_id}"))
    ok(agree(admin_client, "DELETE", f"{url}/{record}"))
    assert_logged("repository_documents", record, *(f"records.{a}" for a in ("created", "updated", "file_uploaded", "file_deleted", "deleted")))


def test_calendar_events(admin_client):
    url = "/api/calendar/events"
    event = ok(admin_client.post(url, json={"title": "Fair", "event_date": "2030-06-01"}), 201)["id"]
    ok(admin_client.patch(f"{url}/{event}", json={"title": "Street fair"}))
    ok(agree(admin_client, "DELETE", f"{url}/{event}"))
    assert_logged("calendar_events", event, *(f"calendar.event_{a}" for a in ("created", "updated", "deleted")))


def test_permit_settings(admin_client):
    url = "/api/permits/admin"
    ok(admin_client.put(f"{url}/settings", json={"general_instructions": "Call first"}))
    assert_logged("permit_portal_settings", 1, "permits.portal_settings_updated")
    kind = ok(admin_client.post(f"{url}/types", json={"name": f"Fence {uid()}"}), 201)["id"]
    use = ok(admin_client.post(f"{url}/uses", json={"permit_type_id": kind, "name": "Wood"}), 201)["id"]
    ok(admin_client.patch(f"{url}/uses/{use}", json={"name": "Metal"}))
    ok(agree(admin_client, "DELETE", f"{url}/uses/{use}"))
    ok(admin_client.patch(f"{url}/types/{kind}", json={"description": "Fences"}))
    ok(agree(admin_client, "DELETE", f"{url}/types/{kind}"))
    assert_logged("permit_types", kind, *(f"permits.type_{a}" for a in ("created", "updated", "deleted")))
    assert_logged("permit_uses", use, *(f"permits.use_{a}" for a in ("created", "updated", "deleted")))


def test_permit_fees(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)["id"]
    url = f"/api/permits/{permit}/fees"
    ok(agree(admin_client, "POST", url, json={"entry_type": "fee", "description": "Review", "amount_dollars": 10}), 201)
    entry = sql("SELECT max(id) FROM permit_fee_entries WHERE permit_id = %s", permit)[0]
    ok(admin_client.patch(f"{url}/{entry}", json={"amount_dollars": 12}))
    ok(agree(admin_client, "DELETE", f"{url}/{entry}"))
    ok(agree(admin_client, "POST", f"{url}/calculate", json={"square_feet": 100, "add_to_ledger": True}))
    assert_logged("permits", permit, *(f"permits.fee_{a}" for a in ("fee", "updated", "deleted", "calculated")))


def test_permit_watchers(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)["id"]
    ok(admin_client.put(f"/api/permits/{permit}/watchers", json={"user_ids": []}))
    assert_logged("permits", permit, "permits.watchers_updated")


def test_contractors(admin_client):
    contractor = make_contractor(admin_client)["id"]
    url = f"/api/permits/contractors/{contractor}"
    ok(admin_client.patch(url, json={"phone": "555-0100"}))
    ok(admin_client.post(f"{url}/coi", files={"file": ("a.pdf", PDF, "application/pdf")}), 201)
    ok(agree(admin_client, "DELETE", f"{url}/coi"))
    ok(agree(admin_client, "DELETE", url))
    assert_logged("contractor_licenses", contractor,
                  *(f"permits.contractor_{a}" for a in ("create", "update", "coi_upload", "coi_delete", "delete")))


def test_imports(admin_client):
    for path, target, action in (
        ("import-csv", "permits", "import_csv"), ("parcels/import-csv", "permit_parcels", "parcels_import_csv"),
        ("contractors/import-csv", "contractor_licenses", "contractors_import_csv"),
    ):
        ok(agree(admin_client, "POST", f"/api/permits/{path}", files={"file": ("a.csv", "applicant_name\nAlex\n", "text/csv")}))
        assert_logged(target, "csv_import", f"permits.{action}")


def test_compliance_programs(admin_client):
    url = "/api/permits/compliance-programs"
    program = ok(admin_client.post(url, json={"property_address": "1 Main St"}), 201)["id"]
    ok(admin_client.patch(f"{url}/{program}", json={"notes": "Call first"}))
    ok(agree(admin_client, "POST", f"{url}/{program}/certificate", reason="Agreed by phone"))
    ok(admin_client.post(f"{url}/{program}/record-inspection", json={"result": "passed"}))
    ok(agree(admin_client, "DELETE", f"{url}/{program}"))
    target = "recurring_compliance_programs"
    assert_logged(target, program, *(f"permits.compliance_{a}" for a in ("create", "update", "certificate_override", "inspect", "delete")))
    ok(agree(admin_client, "POST", f"{url}/send-reminders", json={}))
    assert_logged(target, "bulk", "permits.compliance_reminders")
    ok(agree(admin_client, "POST", "/api/permits/contractors/send-reminders", json={}))
    assert_logged("contractor_licenses", "bulk", "permits.contractor_reminders")
    ok(agree(admin_client, "POST", "/api/permits/reports/send-daily-digest", json={}))
    assert_logged("permits", "digest", "permits.daily_digest")
