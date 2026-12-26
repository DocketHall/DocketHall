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

"""Contracts, resolutions and other documents: who may see them, and adding, changing and deleting them."""
from datetime import date, timedelta
import logging
from urllib.parse import quote

from fastapi import HTTPException, Request

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...civic_time import city_today
from ...db import pool
from ...field_errors import field_error
from ...pdf_accessibility import companions as pdf_companions
from ...rows import Conn, Row
from ...storage import remove_storage_objects
from ...subscriptions import notify_topic_subscribers
from .queries import (
    change_record,
    count_expiring,
    delete_record_row,
    file_visibility,
    files_of_records,
    find_file,
    find_public_file,
    find_record,
    insert_record,
    lock_record,
    newest_records_with,
    number_in_use,
    number_record,
    public_record_facets,
    public_records,
    record_categories,
    staff_records,
    stored_files_of,
)
from .models import RecordCreateIn, RecordPatchIn

logger = logging.getLogger(__name__)

_DECIDES_VISIBILITY = ("is_public", "auto_unpublish_on_expire", "expiration_date")
RECORD_STATUSES = ("active", "pending", "expired", "archived", "superseded")


def record_answers(conn: Conn, rows: list[Row], *, include_internal: bool = True) -> list[dict]:
    """Records as the screens show them, with their files. Notes and names of staff are internal."""
    if not rows:
        return []
    files_by_doc: dict[int, list[dict]] = {}
    for f in files_of_records(conn, [r["id"] for r in rows]):
        files_by_doc.setdefault(f["document_id"], []).append({
            "id": f["id"],
            "document_id": f["document_id"],
            "title": f["title"],
            "filename": f["filename"],
            "content_type": f["content_type"],
            "size_bytes": f["size_bytes"],
            "uploaded_by": f["uploaded_by"] if include_internal else "",
            "created_at": f["created_at"].isoformat() if f["created_at"] else None,
        })

    today = city_today(conn)
    out = []
    for r in rows:
        exp_str = (r["expiration_date"] or "").strip()
        notice_days = int(r["renewal_notice_days"]) if r["renewal_notice_days"] is not None else 30
        expiry_flag = ""
        if exp_str and r["status"] in ("active", "pending"):
            try:
                exp_d = date.fromisoformat(exp_str)
                if exp_d < today:
                    expiry_flag = "expired"
                elif exp_d <= today + timedelta(days=notice_days):
                    expiry_flag = "expiring_soon"
            except (ValueError, OverflowError):
                logger.warning("Records notification or storage cleanup failed", exc_info=True)
        out.append({
            "id": r["id"],
            "doc_number": r["doc_number"],
            "category": r["category"],
            "title": r["title"],
            "counterparty": r["counterparty"],
            "effective_date": r["effective_date"],
            "expiration_date": exp_str,
            "renewal_notice_days": notice_days,
            "status": r["status"],
            "tags": r["tags"],
            "notes": r["notes"] if include_internal else "",
            "is_public": bool(r["is_public"]),
            # Marked public, but taken off the public list because it has expired.
            "hidden_as_expired": bool(r["is_public"]) and not is_publicly_visible(
                {name: r[name] for name in _DECIDES_VISIBILITY}, today
            ),
            "auto_unpublish_on_expire": bool(r["auto_unpublish_on_expire"]),
            "created_by": r["created_by"] if include_internal else "",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            "expiry_flag": expiry_flag,
            "files": files_by_doc.get(r["id"], []),
        })
    return out


def get_record_or_404(conn: Conn, doc_id: int, *, include_internal: bool = True) -> dict:
    row = find_record(conn, doc_id)
    if not row:
        raise HTTPException(status_code=404, detail="Repository record not found")
    return record_answers(conn, [row], include_internal=include_internal)[0]


def optional_iso_date(val: str | None, field_name: str) -> str:
    clean = (val or "").strip()
    if not clean:
        return ""
    try:
        date.fromisoformat(clean)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} (expected YYYY-MM-DD)") from exc
    return clean


def require_new_number(conn: Conn, number: str, *, but_record: int = 0) -> None:
    """Refuse a document number that another record has, so that a number names one record."""
    if number and number_in_use(conn, number, but_record=but_record):
        raise HTTPException(status_code=409, detail=f"Another record already has the number {number}.")


def require_dates_in_order(effective: str, expiration: str) -> None:
    # Both are blank or YYYY-MM-DD, which sorts as dates do.
    if effective and expiration and expiration < effective:
        raise field_error("The expiration date cannot be before the effective date.", "expiration_date")


def is_publicly_visible(rec: dict, today: date | None = None) -> bool:
    if not rec.get("is_public"):
        return False
    if rec.get("auto_unpublish_on_expire") and rec.get("expiration_date"):
        try:
            exp_d = date.fromisoformat(rec["expiration_date"])
            if exp_d < (today or city_today()):
                return False
        except ValueError:
            logger.warning("Malformed expiration_date on auto-unpublishing record; failing closed")
            return False
    return True


def is_file_public(conn: Conn, file_id: int) -> bool:
    """Whether residents can open this file of a public document now."""
    row = file_visibility(conn, file_id)
    if not row or not row["is_public"]:
        return False
    if row["auto_unpublish_on_expire"] and row["expiration_date"]:
        try:
            if date.fromisoformat(str(row["expiration_date"]).strip()) < city_today(conn):
                return False
        except ValueError:
            return False
    return True


def readable_file(conn: Conn, file_id: int, *, include_internal: bool) -> Row | None:
    """Where a file is stored, if the reader may open it. Without ``include_internal``, only while its record is public."""
    if include_internal:
        return find_file(conn, file_id)
    row = find_public_file(conn, file_id)
    if not row or not is_publicly_visible({name: row[name] for name in _DECIDES_VISIBILITY}, city_today(conn)):
        return None
    return row


def search_records(conn: Conn, terms: list[str], *, include_internal: bool, limit: int = 10) -> list[dict]:
    """The newest records with any of these words, for the assistant. Without ``include_internal``, only public ones."""
    today = city_today(conn)
    rows = newest_records_with(
        conn, terms, public_on=None if include_internal else today, search_notes=include_internal, limit=limit
    )
    items = record_answers(conn, rows, include_internal=include_internal)
    return items if include_internal else [item for item in items if is_publicly_visible(item, today)]


def list_public(conn: Conn, *, category: str, year: str, words: str, limit: int, offset: int) -> list[Row]:
    return public_records(
        conn, category=category.strip(), year=year.strip(), words=words.strip(), today=city_today(conn), limit=limit, offset=offset
    )


def public_filters(conn: Conn) -> dict:
    """What residents can narrow the public list by: only what would find something."""
    rows = public_record_facets(conn, today=city_today(conn))
    return {
        "categories": sorted({r["category"] for r in rows if r["category"]}, key=str.lower),
        "years": sorted({r["year"] for r in rows if len(r["year"]) == 4 and r["year"].isdigit()}, reverse=True)
        + (["Undated"] if any(r["year"] == "Undated" for r in rows) else []),
    }


def public_answers(conn: Conn, rows: list[Row]) -> list[dict]:
    """The records residents may see today, with the web version of each file."""
    items = record_answers(conn, rows, include_internal=False)
    states = pdf_companions.public_file_states(conn, "record", [f["id"] for item in items for f in item["files"]])
    for item in items:
        for f in item["files"]:
            f.update(states.get(f["id"], {}))
    today = city_today(conn)
    return [item for item in items if is_publicly_visible(item, today)]


def categories_in_use(conn: Conn) -> list[str]:
    return record_categories(conn)


def list_for_staff(
    conn: Conn, *, category: str, status: str, words: str, expiring_only: bool, limit: int, offset: int
) -> tuple[list[Row], int]:
    """The records asked for, and how many of all records expire soon."""
    today = city_today(conn)
    rows = staff_records(
        conn, category=category.strip(), status=status.strip(), words=words.strip(),
        expiring_on=today if expiring_only else None, limit=limit, offset=offset,
    )
    return rows, count_expiring(conn, today)


def add_record(body: RecordCreateIn, user: dict, *, request: Request | None = None) -> dict:
    """Add a repository record, and tell subscribers if it is public."""
    require_not_demo_mode("Creating repository records")
    if not body.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")
    if body.status not in RECORD_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    eff_date = optional_iso_date(body.effective_date, "effective_date")
    exp_date = optional_iso_date(body.expiration_date, "expiration_date")
    require_dates_in_order(eff_date, exp_date)

    with pool.connection() as conn, conn.transaction():
        require_new_number(conn, body.doc_number.strip())
        doc_id = insert_record(conn, {
            "doc_number": body.doc_number.strip(),
            "category": body.category.strip() or "Resolution",
            "title": body.title.strip(),
            "counterparty": body.counterparty.strip(),
            "effective_date": eff_date,
            "expiration_date": exp_date,
            "renewal_notice_days": min(3650, max(0, int(body.renewal_notice_days))),
            "status": body.status,
            "tags": body.tags.strip(),
            "notes": body.notes.strip(),
            "is_public": body.is_public,
            "auto_unpublish_on_expire": body.auto_unpublish_on_expire,
            "created_by": user["username"],
        })
        if not body.doc_number.strip():
            number_record(conn, doc_id, city_today(conn).year)
        rec = get_record_or_404(conn, doc_id)
        record_audit(user["username"], "records.created", "repository_documents", doc_id, f"Created record {rec['doc_number']}: {rec['title']}", conn=conn)
        if rec["is_public"]:
            notify_topic_subscribers(
                "records",
                f"[DocketHall] New Public Record Published: {rec['title']}",
                f"{rec['category']}: {rec['title']} ({rec['doc_number']}) has been published to Public Records.",
                link_path=f"/#records/{quote(rec['doc_number'], safe='')}",
                request=request,
                conn=conn,
            )
    return rec


def edit_record(doc_id: int, body: RecordPatchIn, user: dict) -> dict:
    """Change a repository record, and tell subscribers if it becomes public."""
    require_not_demo_mode("Updating repository records")
    if body.status is not None and body.status not in RECORD_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    eff_date = optional_iso_date(body.effective_date, "effective_date") if body.effective_date is not None else None
    exp_date = optional_iso_date(body.expiration_date, "expiration_date") if body.expiration_date is not None else None
    if body.title is not None and not body.title.strip():
        raise field_error("Title is required", "title")
    # A number or category cannot be emptied. None leaves a value as it is.
    changes = {
        "doc_number": (body.doc_number or "").strip() or None,
        "category": (body.category or "").strip() or None,
        "title": (body.title or "").strip() or None,
        "counterparty": body.counterparty.strip() if body.counterparty is not None else None,
        "effective_date": eff_date,
        "expiration_date": exp_date,
        "renewal_notice_days": min(3650, max(0, int(body.renewal_notice_days))) if body.renewal_notice_days is not None else None,
        "status": body.status,
        "tags": body.tags.strip() if body.tags is not None else None,
        "notes": body.notes.strip() if body.notes is not None else None,
        "is_public": body.is_public,
        "auto_unpublish_on_expire": body.auto_unpublish_on_expire,
    }
    with pool.connection() as conn, conn.transaction():
        prev = lock_record(conn, doc_id)
        if not prev:
            raise HTTPException(status_code=404, detail="Repository record not found")
        number = str(changes["doc_number"] or "")
        # Records that already share a number can still be edited, so that one of them can be renumbered.
        if number and number.lower() != prev["doc_number"].lower():
            require_new_number(conn, number, but_record=doc_id)
        change_record(conn, doc_id, {name: value for name, value in changes.items() if value is not None})
        rec = get_record_or_404(conn, doc_id)
        if eff_date is not None or exp_date is not None:
            require_dates_in_order(rec["effective_date"], rec["expiration_date"])
        record_audit(user["username"], "records.updated", "repository_documents", doc_id, f"Updated record {rec['doc_number']}: {rec['title']}", conn=conn)
        if not prev["is_public"] and rec["is_public"]:
            notify_topic_subscribers("records", f"New Public Record: {rec['title']}", f"{rec['category']} — {rec['title']}", link_path=f"/#records/{quote(rec['doc_number'], safe='')}", conn=conn)
    return rec


def remove_record(doc_id: int, user: dict) -> None:
    require_not_demo_mode("Deleting repository records")
    with pool.connection() as conn, conn.transaction():
        parent = lock_record(conn, doc_id)
        if not parent:
            raise HTTPException(status_code=404, detail="Repository record not found")
        files = stored_files_of(conn, doc_id)
        keys = [f["object_key"] for f in files]
        keys += pdf_companions.forget_originals(conn, "record", [f["id"] for f in files])
        delete_record_row(conn, doc_id)
        record_audit(user["username"], "records.deleted", "repository_documents", doc_id, f"Deleted record {parent['doc_number']}: {parent['title']}", conn=conn)
    remove_storage_objects(keys)
