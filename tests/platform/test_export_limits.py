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

import csv

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.questions import agree


def _form_answers(admin):
    form = ok(agree(admin, "POST", "/api/forms", json={"title": "Survey", "fields": [{"label": "Note"}]}), 201)["id"]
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


def _notice_responses(admin):
    notice = ok(agree(admin, "POST", "/api/notices", json={"title": "Road work", "category": "bid", "body": "Plans"}), 201)["id"]
    sql("INSERT INTO city_notice_responses (notice_id, response_type, applicant_name, applicant_email) "
        "SELECT %s, 'bid_planholder', 'Pat', 'pat@example.com' FROM generate_series(1, 10100)", notice)
    return f"/api/notices/{notice}/responses.csv"


def _records_requests(admin):
    sql("INSERT INTO public_records_requests (request_number, requester_name, subject) "
        "SELECT 'PRR-' || n, 'Pat', 'Minutes' FROM generate_series(1, 10100) n")
    return "/api/records/requests/export.csv"


@pytest.mark.parametrize("make", [_form_answers, _permits, _assessor, _inspector, _notice_responses, _records_requests])
def test_a_spreadsheet_stops_at_ten_thousand_rows_and_says_so(admin_client, make):
    from app.answers.csv_utils import CUT_SHORT

    res = admin_client.get(make(admin_client))
    assert res.status_code == 200, res.text
    assert 10_000 <= res.text.count("\r\n") <= 10_010
    assert res.headers["X-File-Note"] == CUT_SHORT
    assert next(csv.reader([res.text.splitlines()[-1]])) == [CUT_SHORT]


@pytest.mark.parametrize("kind", ["assessor", "inspector"])
def test_a_report_on_screen_says_when_permits_are_left_out(admin_client, kind):
    _copy_permit(admin_client)
    url = f"/api/permits/reports/{kind}?start_date=2026-01-01&end_date=2026-12-31"
    cut = ok(admin_client.get(url))
    assert (len(cut["rows"]), cut["cut_short"]) == (10_000, True)
    # Exactly as many as fit is a complete report.
    # Compared with one id: with IN, PostgreSQL may run the inner query again for each permit, which takes minutes.
    sql("DELETE FROM permits WHERE id <= (SELECT id FROM permits ORDER BY id DESC OFFSET 10000 LIMIT 1)")
    whole = ok(admin_client.get(url))
    assert (len(whole["rows"]), whole["cut_short"]) == (10_000, False)
    res = admin_client.get(url.replace(f"{kind}?", f"{kind}.csv?"))
    assert "X-File-Note" not in res.headers and "not complete" not in res.text
