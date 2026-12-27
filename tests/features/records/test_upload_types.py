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


import pytest

from tests.support.payments import ok, sql, uid
from tests.support.permits import make_contractor
from tests.support.website import picture


@pytest.fixture(params=["record", "request", "contractor"])
def upload(request, admin_client):
    """Send a file to one of the places staff keep documents."""
    if request.param == "record":
        url = f"/api/records/{ok(admin_client.post('/api/records', json={'title': 'Lease'}), 201)['id']}/files"
    elif request.param == "request":
        row = sql("INSERT INTO public_records_requests (request_number, requester_name, subject) VALUES (%s, 'Alex', 'Budget') RETURNING id", uid())
        url = f"/api/records/requests/{row[0]}/fulfillment-file"
    else:
        url = f"/api/permits/contractors/{make_contractor(admin_client)['id']}/coi"
    return lambda name, data, claimed: admin_client.post(url, files={"file": (name, data, claimed)}).status_code


@pytest.mark.parametrize(("name", "data"), [
    ("page.html", b"<script>alert(1)</script>"), ("run.exe", b"MZ"), ("plan.pdf", b"<script>alert(1)</script>"), ("photo.png", b"GIF89a"),
])
def test_uploads_must_be_documents_of_the_type_they_claim(upload, name, data):
    assert upload(name, data, "text/plain") == 400


def test_the_stored_type_comes_from_the_file_not_the_sender(upload, monkeypatch):
    from app import storage

    kept = []
    real = storage.LocalStorageClient.put_object

    def put_object(self, *args, content_type="", **kwargs):
        kept.append(content_type)
        return real(self, *args, content_type=content_type, **kwargs)

    monkeypatch.setattr(storage.LocalStorageClient, "put_object", put_object)
    assert upload("scan.png", picture(), "text/html") in (200, 201)
    assert kept == ["image/png"]
