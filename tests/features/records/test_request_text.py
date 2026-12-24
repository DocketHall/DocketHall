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
    assert anon_client.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "\r\n"}).status_code == 400
