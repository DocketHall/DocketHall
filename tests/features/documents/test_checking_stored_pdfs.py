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

"""The accessibility check of stored PDFs works through them in limited portions."""

import pytest

from tests.support.backup import store
from tests.support.payments import ok, sql, uid


@pytest.fixture()
def notices(api_client):
    for _ in range(2):
        key = store(f"notices/{uid()}.pdf", b"%PDF-1.4 a stored file")
        sql("INSERT INTO city_notices (title, attachment_key, attachment_filename) VALUES ('Bid', %s, 'bid.pdf')", key)


def check(client, **params):
    return client.get("/api/pdf/audit", params={"module": "City Notices", **params})


def test_one_check_stops_after_reading_enough(admin_client, notices, monkeypatch):
    from app.pdf_accessibility import remediate as pdf_remediate

    whole = ok(check(admin_client))["summary"]
    assert (whole["scanned"], whole["truncated"], whole["next_offset"]) == (2, False, None)
    monkeypatch.setattr(pdf_remediate, "_MAX_AUDIT_TOTAL_BYTES", 10)
    part = ok(check(admin_client))["summary"]
    assert (part["scanned"], part["truncated"], part["next_offset"]) == (1, True, 1)


@pytest.mark.parametrize("params", [{"limit": 51}, {"limit": 0}, {"offset": -1}])
def test_a_portion_is_at_most_fifty_files(admin_client, params):
    assert check(admin_client, limit=50, offset=0).status_code == 200
    assert check(admin_client, **params).status_code == 422


def test_a_file_that_cannot_be_checked_is_reported_without_inner_details(admin_client, notices, monkeypatch):
    from app.pdf import check as pdf_check

    def fail(*_args, **_kwargs):
        raise RuntimeError("refused by 10.0.0.7 with key sk-12345")

    monkeypatch.setattr(pdf_check, "check_pdf_compliance", fail)
    res = check(admin_client)
    assert [i["checks"][0]["detail"] for i in ok(res)["items"]] == ["Could not read or parse PDF"] * 2
    assert "sk-12345" not in res.text
