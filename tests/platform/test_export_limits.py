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


"""Spreadsheets hold at most 10,000 rows, so one download cannot use up the server's memory."""

import pytest

from tests.support.payments import make_permit, ok, sql


def _form_answers(admin):
    form = ok(admin.post("/api/forms", json={"title": "Survey", "fields": [{"label": "Note"}]}), 201)["id"]
    sql("INSERT INTO city_form_submissions (form_id, submitter_name) SELECT %s, 'Pat' FROM generate_series(1, 10100)", form)
    return f"/api/forms/{form}/submissions.csv"


def _permits(admin):
    _copy_permit(admin)
    return "/api/permits/export.csv"


def _copy_permit(admin):
    make_permit(admin, admin)
    columns = [r for r in sql("SELECT array_agg(column_name::text) FROM information_schema.columns "
                              "WHERE table_schema = 'public' AND table_name = 'permits' "
                              "AND column_name NOT IN ('id', 'permit_number', 'verify_code')")[0]]
    names = ", ".join(columns)
    sql(f"INSERT INTO permits (permit_number, {names}) SELECT 'COPY-' || n, {names} FROM permits, generate_series(1, 10100) n")
    sql("UPDATE permits SET status = 'issued', issued_at = '2026-06-15'")


def _assessor(admin):
    _copy_permit(admin)
    return "/api/permits/reports/assessor.csv?start_date=2026-01-01&end_date=2026-12-31"


def _inspector(admin):
    _copy_permit(admin)
    return "/api/permits/reports/inspector.csv?start_date=2026-01-01&end_date=2026-12-31"


@pytest.mark.parametrize("make", [_form_answers, _permits, _assessor, _inspector])
def test_a_spreadsheet_stops_at_ten_thousand_rows(admin_client, make):
    res = admin_client.get(make(admin_client))
    assert res.status_code == 200, res.text
    assert 10_000 <= res.text.count("\r\n") <= 10_010
