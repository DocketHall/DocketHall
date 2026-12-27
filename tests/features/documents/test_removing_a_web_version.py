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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""The accessible web version of a PDF can be read by the staff it belongs to and removed by an administrator."""

from tests.support.integrations import staff
from tests.support.payments import ok, sql
from tests.support.questions import agree


def test_a_removed_web_version_is_gone_for_everyone(admin_client, anon_client):
    notice = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Hearing", "body": "Monday", "is_published": True}), 201)["id"]
    sql("INSERT INTO accessible_html_companions (source_type, source_id, title, html_content, status, source_sha256) "
        "VALUES ('notice', %s, 'Hearing', '<p>On Monday</p>', 'draft', 'x')", notice)
    url, public = f"/api/pdf/companions/notice/{notice}", f"/api/pdf/public/companions/notice/{notice}"
    assert ok(staff("notices.manage").get(url))["html_content"] == "<p>On Monday</p>"
    assert staff("records.manage").get(url).status_code == 403
    assert anon_client.get(public).status_code == 404  # still a draft
    sql("UPDATE accessible_html_companions SET status = 'approved'")
    assert anon_client.get(public).status_code == 200
    asked = admin_client.delete(url)
    assert asked.status_code == 409 and anon_client.get(public).status_code == 200
    assert ok(agree(admin_client, "DELETE", url)) == {"deleted": True, "source_type": "notice", "source_id": notice}
    assert anon_client.get(public).status_code == admin_client.get(url).status_code == admin_client.delete(url).status_code == 404
