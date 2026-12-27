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

"""When an application was sent in is said in one way: a draft has not been, and one sent later was not sent when it was begun."""

import csv
import io

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import pdf_text

SENT = "2026-02-03T18:00:00+00:00"


def test_the_date_is_that_of_sending_it(admin_client, applicant_client):
    parcel = f"PID-{uid()}"
    draft = make_permit(admin_client, applicant_client, save_as_draft=True, parcel_id=parcel, property_address="9 Date Ln")
    permit = make_permit(admin_client, applicant_client, parcel_id=parcel, property_address="9 Date Ln")
    sql("UPDATE permits SET created_at = '2026-01-02T18:00:00+00:00' WHERE id = ANY(%s)", [draft["id"], permit["id"]])
    sql("UPDATE permit_activity_log SET created_at = %s WHERE permit_id = %s AND action = 'Submitted'", SENT, permit["id"])

    def dates(rows):
        return {r["permit_number"]: r["submitted_at"] for r in rows if r["parcel_id"] == parcel}

    expected = {permit["permit_number"]: SENT, draft["permit_number"]: None}
    assert dates(ok(applicant_client.get("/api/permits/mine"))) == expected
    assert dates(ok(admin_client.get(f"/api/permits/parcels/profile?parcel_id={parcel}"))["permits"]) == expected
    papers = [" ".join(pdf_text(applicant_client.get(f"/api/permits/{p['id']}/pdf").content).split()) for p in (permit, draft)]
    assert "Submitted3Feb2026" in papers[0]
    assert "Notsubmittedyet" in papers[1]
    listed = list(csv.DictReader(io.StringIO(admin_client.get(f"/api/permits/export.csv?q={parcel}").text.lstrip("\ufeff"))))
    assert [row["Submitted At"][:10] for row in listed] == ["2026-02-03"]


def test_a_property_the_city_knows_nothing_about_is_not_found(admin_client, applicant_client):
    parcel = f"PID-{uid()}"
    url = "/api/permits/parcels/profile?parcel_id="
    assert ok(admin_client.get(url + parcel))["found"] is False
    make_permit(admin_client, applicant_client, parcel_id=parcel)
    assert ok(admin_client.get(url + parcel))["found"] is True
