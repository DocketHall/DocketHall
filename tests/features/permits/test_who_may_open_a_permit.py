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


"""Another applicant is refused at every address that takes a permit's number, and staff are not."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import sign_up
from tests.support.questions import agree


@pytest.fixture()
def permit(admin_client, applicant_client):
    """A draft of somebody else's, linked to another permit of theirs."""
    draft, other = (make_permit(admin_client, applicant_client)["id"] for _ in range(2))
    sql("UPDATE permits SET status = 'draft' WHERE id = %s", draft)
    link = sql("INSERT INTO permit_links (source_permit_id, target_permit_id, link_type) VALUES (%s, %s, 'related') RETURNING id", draft, other)[0]
    return draft, link


@pytest.mark.parametrize(("method", "path", "body", "refusal"), [
    ("GET", "", None, "Access denied"),
    ("GET", "/pdf", None, "Access denied"),
    ("PATCH", "/draft", {"project_name": "Mine"}, "You can only edit your own draft permits"),
    ("POST", "/submit", None, "You can only submit your own draft permits"),
    ("POST", "/resubmit", None, "You can only send back your own applications"),
    ("DELETE", "", None, "You can only delete your own draft permits"),
    ("DELETE", "/links/{link}", None, "Access denied"),
])
def test_another_applicant_is_refused_and_staff_are_not(admin_client, api_app, permit, method, path, body, refusal):
    number, link = permit
    url = f"/api/permits/{number}{path.format(link=link)}"
    res = sign_up(api_app).request(method, url, json=body)
    assert (res.status_code, res.json()["detail"]) == (403, refusal)
    assert admin_client.request(method, url, json=body).status_code != 403


def test_an_applicant_deletes_a_draft_of_their_own_but_not_a_sent_application(applicant_client, permit):
    number, _ = permit
    sql("UPDATE permits SET status = 'submitted' WHERE id = %s", number)
    res = applicant_client.delete(f"/api/permits/{number}")
    assert (res.status_code, res.json()["detail"]) == (403, "You can only delete your own draft permits")
    sql("UPDATE permits SET status = 'draft' WHERE id = %s", number)
    ok(agree(applicant_client, "DELETE", f"/api/permits/{number}"))


def test_an_applicant_cannot_link_to_another_persons_permit(api_app, admin_client, applicant_client, permit):
    number, _ = permit
    stranger = sign_up(api_app)
    own = make_permit(admin_client, stranger)["id"]
    sql("UPDATE permits SET status = 'draft' WHERE id = %s", own)
    res = stranger.post(f"/api/permits/{own}/links", json={"related_permit_id": number})
    assert (res.status_code, res.json()["detail"]) == (403, "Cannot link to another applicant's permit")
    link = sql("INSERT INTO permit_links (source_permit_id, target_permit_id, link_type) VALUES (%s, %s, 'related') RETURNING id", own, number)[0]
    res = stranger.delete(f"/api/permits/{own}/links/{link}")
    assert (res.status_code, res.json()["detail"]) == (403, "Cannot remove a link to another applicant's permit")
