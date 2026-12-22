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

"""Text sent along with a PDF for repair or conversion is limited in length."""

import pytest


@pytest.mark.parametrize(("path", "field", "limit"), [
    ("remediate", "title", 240), ("remediate", "language", 24), ("accessible-html", "title", 240),
])
def test_long_titles_and_languages_are_refused(admin_client, path, field, limit):
    def send(length):
        return admin_client.post(f"/api/pdf/{path}", data={field: "x" * length}, files={"file": ("a.pdf", b"not a pdf")})

    assert send(limit).status_code == 400  # read, and found not to be a PDF
    refused = send(limit + 1)
    assert refused.status_code == 422
    assert refused.json()["detail"][0]["loc"] == ["body", field]
