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
from contextlib import contextmanager

from tests.support.payments import sql
from tests.support.pdf_files import small_pdf


def test_a_parcel_deleted_during_the_upload_is_reported_as_missing(admin_client, monkeypatch):
    from app.modules.permits.parcels import surveys

    parcel = sql("INSERT INTO permit_parcels (parcel_id, address) VALUES ('P-9', '12 Elm St') RETURNING id")[0]
    store = surveys.staged_object

    @contextmanager
    def deleted_meanwhile(*args, **kwargs):
        with store(*args, **kwargs) as staged:
            sql("DELETE FROM permit_parcels WHERE id = %s", parcel)
            yield staged

    monkeypatch.setattr(surveys, "staged_object", deleted_meanwhile)
    res = admin_client.post(f"/api/permits/parcels/{parcel}/surveys", files={"file": ("survey.pdf", small_pdf(), "application/pdf")})
    assert res.status_code == 404, res.text
    assert res.json()["detail"] == "Parcel not found"
