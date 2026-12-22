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


"""Checking a file that is not really a PDF."""


def test_the_answer_does_not_repeat_the_parsers_error(admin_client):
    res = admin_client.post("/api/pdf/check", files={"file": ("a.pdf", b"%PDF-1.7\nnot really", "application/pdf")})
    assert res.status_code == 400
    assert res.json() == {"detail": "Unable to parse PDF document"}
