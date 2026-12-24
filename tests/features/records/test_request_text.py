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

"""What residents type in a records request fits in the emails about it."""

from tests.support.payments import ok, sql


def test_a_subject_on_two_lines_is_put_on_one(anon_client):
    ok(anon_client.post("/api/records/requests/public", json={
        "requester_name": "Pat\r\nDoe", "subject": "Leases\nfor  the\tpark", "department": "City\nClerk", "description": "One\nTwo"}), 201)
    assert sql("SELECT requester_name, subject, department, description FROM public_records_requests") == (
        "Pat Doe", "Leases for the park", "City Clerk", "One\nTwo")


def test_a_subject_of_line_breaks_is_no_subject(anon_client):
    res = anon_client.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "\r\n"})
    assert (res.status_code, res.json()["detail"][0]["loc"]) == (400, ["body", "subject"])


def test_a_request_needs_no_contact_details_and_is_followed_by_its_number(admin_client, anon_client):
    url = "/api/records/requests"
    number = ok(anon_client.post(f"{url}/public", json={"subject": "Budget"}), 201)["request_number"]
    [listed] = ok(admin_client.get(url))
    assert (listed["requester_name"], listed["requester_email"], listed["requester_phone"]) == ("", "", "")
    ok(admin_client.post(f"{url}/{listed['id']}/fulfillment-file", files={"file": ("budget.txt", b"The budget", "text/plain")}))
    ok(admin_client.patch(f"{url}/{listed['id']}", json={"response_notes": "Two pages.", "status": "fulfilled"}))
    seen = ok(anon_client.get(f"{url}/public-lookup", params={"request_number": number}))
    assert (seen["status"], seen["response_notes"], seen["fulfillment_filename"]) == ("fulfilled", "Two pages.", "budget.txt")
    assert anon_client.get(f"{url}/public-download/{number}").content == b"The budget"


def test_contact_details_that_are_given_must_work(anon_client):
    for field, bad in (("requester_email", "pat"), ("requester_phone", "call me")):
        res = anon_client.post("/api/records/requests/public", json={"subject": "Budget", field: bad})
        assert (res.status_code, res.json()["detail"][0]["loc"]) == (422, ["body", field])
