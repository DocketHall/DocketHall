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


"""Staff work on the answers residents send with a form."""

from tests.support.complaints import audits
from tests.support.payments import ok, sql
from tests.support.questions import agree


def test_a_changed_answer_is_recorded(admin_client):
    form = ok(agree(admin_client, "POST", "/api/forms", json={"title": "Survey", "fields": [{"label": "Note"}]}), 201)["id"]
    answer = sql("INSERT INTO city_form_submissions (form_id) VALUES (%s) RETURNING id", form)[0]
    ok(admin_client.patch(f"/api/forms/submissions/{answer}", json={"staff_notes": "Called back"}))
    assert audits("form.submission") == [("admin", "form.submission_update", "city_form_submissions", str(answer))]
