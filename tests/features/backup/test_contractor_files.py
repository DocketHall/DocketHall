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


import io
import zipfile

from tests.support.payments import sql, uid
from tests.support.permits import make_contractor


def test_a_backup_holds_contractor_files(admin_client):
    from app.storage import document_bucket, document_storage

    contractor = make_contractor(admin_client)["id"]
    current, older = (f"contractors/{contractor}/{uid()}.pdf" for _ in range(2))
    for key in (current, older):
        document_storage().put_object(document_bucket(), key, io.BytesIO(b"%PDF-"), length=5, content_type="application/pdf")
    sql("UPDATE contractor_licenses SET coi_object_key = %s WHERE id = %s", current, contractor)
    sql("INSERT INTO contractor_documents (contractor_id, doc_category, filename, object_key) VALUES (%s, 'COI', 'old.pdf', %s)", contractor, older)
    with zipfile.ZipFile(io.BytesIO(admin_client.get("/api/backup/export").content)) as archive:
        assert {f"files/{current}", f"files/{older}"} <= set(archive.namelist())
