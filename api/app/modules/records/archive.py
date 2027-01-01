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

"""Keeping a document from elsewhere, such as an agenda item, in the city's records."""
from ...values.civic_time import city_today
from ...registry.offers import ArchivedRecord, RecordsArchive
from ...db.rows import Conn
from ...registry.tool_helpers import require_screen_limits
from .documents import get_record_or_404, publish_if_shown, refuse_taken_number, require_dates_in_order
from .queries import insert_record, insert_record_file, number_record
from .models import RecordCreateIn


def _add(conn: Conn, record: ArchivedRecord, *, created_by: str) -> int:
    """Add an active record with its files, which are already in storage."""
    values = record._asdict()
    files = values.pop("files")
    require_dates_in_order(record.effective_date, record.expiration_date)
    with refuse_taken_number(record.doc_number):
        record_id = insert_record(conn, {**values, "status": "active", "created_by": created_by})
    for file in files:
        insert_record_file(conn, {**file._asdict(), "document_id": record_id, "uploaded_by": created_by})
    return record_id


def archive_record(conn: Conn, record: ArchivedRecord, *, created_by: str) -> int:
    """Add an active record under the number it came with. Staff are asked first if it is public."""
    record_id = _add(conn, record, created_by=created_by)
    publish_if_shown(conn, get_record_or_404(conn, record_id))
    return record_id


def archive_with_number(conn: Conn, record: ArchivedRecord, *, created_by: str) -> tuple[int, str]:
    """The same, with the next number instead of one from elsewhere. Returns the ID and the number."""
    require_screen_limits(RecordCreateIn, title=record.title, category=record.category, notes=record.notes)
    year = city_today(conn).year
    record_id = _add(conn, record, created_by=created_by)
    number = number_record(conn, record_id, year)
    publish_if_shown(conn, get_record_or_404(conn, record_id))
    return record_id, number


RECORDS_ARCHIVE = RecordsArchive(archive=archive_record, archive_with_number=archive_with_number)
