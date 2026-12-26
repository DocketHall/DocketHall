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

"""The SQL behind complaints. Work orders and assets have their own, and the City Code is read in ``city_code``."""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from psycopg import sql
from psycopg.types.json import Jsonb

from ...offers import CaseTotals, CodeCase, CodeCases
from ...rows import Conn, Row, returned_row
from ...writes import NOW, insert_row, update_row, upsert_row

_CASE_COLS = (
    "id, complaint_number, intake_channel, is_anonymous, is_real_property_complaint, "
    "complainant_user_id, complainant_username, complainant_name, complainant_email, "
    "complainant_phone, complainant_address, "
    "subject_property_address, subject_person_name, ordinance_section, "
    "conduct_description, date_observed, "
    "status, assigned_to, assisting_agency, investigation_report, internal_notes, "
    "nov_issued_at, nov_issuing_official, nov_violation_datetime, "
    "nov_required_action, nov_compliance_deadline, hearing_requested_at, "
    "council_meeting_date, final_resolution, resolved_at, "
    "created_at, updated_at, "
    "code_section_id, enforcement_stage, reinspection_date, citation_amount_cents, citation_issued_at, "
    "nov_observed_violation, nov_hearing_days"
)


def now_unless_set(column: str) -> sql.Composable:
    """The time of the first change that set the column."""
    return sql.SQL("COALESCE({}, now())").format(sql.Identifier(column))


# ------------------------------------------------------------------ settings


def save_settings(
    conn: Conn, *, code_citation: str, privacy_statute: str, max_compliance_days: int, presets: list[str],
    hearing_body: str, hearing_request_days: int, hearing_instructions: str,
) -> None:
    upsert_row(conn, "complaint_settings", "id", {
        "id": 1,
        "code_citation": code_citation,
        "privacy_statute": privacy_statute,
        "max_compliance_days": max_compliance_days,
        "ordinance_presets": Jsonb(presets),
        "hearing_body": hearing_body,
        "hearing_request_days": hearing_request_days,
        "hearing_instructions": hearing_instructions,
        "updated_at": NOW,
    })


# ------------------------------------------------------------------ cases


def case_row(conn: Conn, complaint_id: int, *, lock: bool = False) -> Row | None:
    return conn.execute(
        f"SELECT {_CASE_COLS} FROM complaints WHERE id = %s" + (" FOR UPDATE" if lock else ""), (complaint_id,)
    ).fetchone()


def case_by_number(conn: Conn, number: str) -> Row | None:
    """The case with this number, which must be given in capitals."""
    return conn.execute(f"SELECT {_CASE_COLS} FROM complaints WHERE UPPER(complaint_number) = %s", (number,)).fetchone()


def find_cases(
    conn: Conn, limit: int, offset: int, *,
    text: str = "", text_columns: tuple[str, ...] = (), status: str = "", ordinance: str = "",
    filed_by: int | None = None, acted_on: bool = False,
) -> list[Row]:
    """Cases with `text` in one of the columns, newest first.

    `filed_by` is the ID of the account that filed them. With `acted_on`, only those staff have moved on.
    """
    clauses: list[sql.Composable] = [sql.SQL("TRUE")]
    params: list = []
    if acted_on:
        clauses.append(sql.SQL("status <> 'submitted'"))
    if filed_by is not None:
        clauses.append(sql.SQL("complainant_user_id = %s"))
        params.append(filed_by)
    if text:
        matches = [sql.SQL("{} ILIKE %s").format(sql.Identifier(column)) for column in text_columns]
        clauses.append(sql.SQL("({})").format(sql.SQL(" OR ").join(matches)))
        params += [f"%{text}%"] * len(text_columns)
    if status:
        clauses.append(sql.SQL("status = %s"))
        params.append(status)
    if ordinance:
        clauses.append(sql.SQL("ordinance_section ILIKE %s"))
        params.append(f"%{ordinance}%")
    return conn.execute(
        sql.SQL("SELECT {} FROM complaints WHERE {} ORDER BY id DESC LIMIT %s OFFSET %s").format(
            sql.SQL(_CASE_COLS), sql.SQL(" AND ").join(clauses)
        ),
        (*params, limit, offset),
    ).fetchall()


def case_counts(conn: Conn, today: str) -> Row:
    return returned_row(conn.execute(
        "SELECT "
        "  COUNT(*) AS total, "
        "  COUNT(*) FILTER (WHERE status NOT IN ('resolved', 'dismissed')) AS open_count, "
        "  COUNT(*) FILTER (WHERE status = 'notice_of_violation' AND COALESCE(BTRIM(nov_compliance_deadline), '') <> '' AND BTRIM(nov_compliance_deadline) < %s) AS overdue_nov_count, "
        "  ROUND(AVG(GREATEST(0.0, EXTRACT(EPOCH FROM (COALESCE(resolved_at, updated_at) - created_at)) / 86400.0)) "
        "        FILTER (WHERE status IN ('resolved', 'dismissed') AND created_at IS NOT NULL AND COALESCE(resolved_at, updated_at) IS NOT NULL)::numeric, 1) AS avg_resolution_days "
        "FROM complaints",
        (today,),
    ))


def insert_case(conn: Conn, values: dict) -> int:
    return insert_row(conn, "complaints", values)["id"]


def set_case_number(conn: Conn, complaint_id: int, number: str) -> Row:
    return returned_row(conn.execute(
        f"UPDATE complaints SET complaint_number = %s WHERE id = %s RETURNING {_CASE_COLS}", (number, complaint_id)
    ))


def lock_before_change(conn: Conn, complaint_id: int) -> Row | None:
    """What an edit is compared with, locked until the transaction ends."""
    return conn.execute(
        "SELECT status, enforcement_stage, citation_amount_cents, final_resolution, investigation_report, "
        "nov_issued_at, nov_observed_violation "
        "FROM complaints WHERE id = %s FOR UPDATE",
        (complaint_id,),
    ).fetchone()


def update_case(conn: Conn, complaint_id: int, changes: list[tuple[str, Any]]) -> Row:
    """Set each (column, value). A value that is SQL is written into the statement as it is."""
    sets: list[sql.Composable] = [sql.SQL("updated_at = now()")]
    params: list = []
    for column, value in changes:
        if isinstance(value, sql.Composable):
            sets.append(sql.SQL("{} = {}").format(sql.Identifier(column), value))
        else:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(column)))
            params.append(value)
    return returned_row(conn.execute(
        sql.SQL("UPDATE complaints SET {} WHERE id = %s RETURNING {}").format(sql.SQL(", ").join(sets), sql.SQL(_CASE_COLS)),
        (*params, complaint_id),
    ))


def record_notice(
    conn: Conn, complaint_id: int, *,
    official: str, happened: str, observed: str, action: str, deadline: str, hearing_days: int,
) -> Row | None:
    return update_row(conn, "complaints", {
        "status": "notice_of_violation",
        "enforcement_stage": "formal_nov",
        "nov_issued_at": NOW,
        "nov_issuing_official": official,
        "nov_violation_datetime": happened,
        "nov_observed_violation": observed,
        "nov_required_action": action,
        "nov_compliance_deadline": deadline,
        "nov_hearing_days": hearing_days,
        "updated_at": NOW,
    }, {"id": complaint_id}, _CASE_COLS)


def account_name(conn: Conn, user_id: int) -> Row | None:
    return conn.execute(
        "SELECT COALESCE(first_name, '') AS first_name, COALESCE(last_name, '') AS last_name, "
        "COALESCE(title, '') AS title FROM users WHERE id = %s",
        (user_id,),
    ).fetchone()


def touch_case(conn: Conn, complaint_id: int) -> None:
    conn.execute("UPDATE complaints SET updated_at = now() WHERE id = %s", (complaint_id,))


def lock_case_number(conn: Conn, complaint_id: int) -> str | None:
    """The case's number, with the case locked until the transaction ends."""
    row = conn.execute("SELECT complaint_number FROM complaints WHERE id = %s FOR UPDATE", (complaint_id,)).fetchone()
    return row["complaint_number"] if row else None


def delete_case(conn: Conn, complaint_id: int) -> None:
    conn.execute("DELETE FROM complaints WHERE id = %s", (complaint_id,))


def account_email(conn: Conn, user_id: int) -> str:
    row = conn.execute("SELECT email FROM users WHERE id = %s", (user_id,)).fetchone()
    return (row["email"] or "").strip() if row else ""


# ------------------------------------------------------------------ history


def activity_rows(conn: Conn, complaint_ids: list[int], include_internal: bool) -> list[Row]:
    return conn.execute(
        "SELECT id, complaint_id, action, actor_username, is_internal, note, created_at, "
        "       EXISTS (SELECT 1 FROM users u WHERE u.username = actor_username AND u.role IN ('applicant', 'read_only')) AS actor_is_public "
        "FROM complaint_activity_log WHERE complaint_id = ANY(%s) "
        + ("" if include_internal else "AND is_internal = FALSE ")
        + "ORDER BY id DESC",
        (complaint_ids,),
    ).fetchall()


def add_activity(conn: Conn, complaint_id: int, action: str, actor: str, note: str, *, is_internal: bool = False) -> None:
    conn.execute(
        "INSERT INTO complaint_activity_log (complaint_id, action, actor_username, is_internal, note) "
        "VALUES (%s, %s, %s, %s, %s)",
        (complaint_id, action, actor, is_internal, note),
    )


# ------------------------------------------------------------------ messages


def message_rows(conn: Conn, complaint_ids: list[int], include_internal: bool) -> list[Row]:
    return conn.execute(
        "SELECT id, complaint_id, sender_username, sender_role, is_internal, body, created_at "
        "FROM complaint_messages WHERE complaint_id = ANY(%s) "
        + ("" if include_internal else "AND is_internal = FALSE ")
        + "ORDER BY id ASC",
        (complaint_ids,),
    ).fetchall()


def count_messages(conn: Conn, complaint_id: int) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s", (complaint_id,)))[0]


def add_message(conn: Conn, complaint_id: int, user: dict, text: str, *, is_internal: bool) -> None:
    conn.execute(
        "INSERT INTO complaint_messages (complaint_id, sender_username, sender_role, is_internal, body) "
        "VALUES (%s, %s, %s, %s, %s)",
        (complaint_id, user["username"], user["role"], is_internal, text),
    )


# ------------------------------------------------------------------ documents


def document_rows(
    conn: Conn, complaint_ids: list[int], include_confidential: bool, include_pending: bool, own_uploader: str
) -> list[Row]:
    query = (
        "SELECT id, complaint_id, doc_category, is_confidential, title, filename, "
        "       content_type, size_bytes, uploaded_by, created_at, pending_review "
        "FROM complaint_documents WHERE complaint_id = ANY(%s) "
    )
    params: list = [complaint_ids]
    if not include_confidential:
        # Someone may always see what they uploaded themselves.
        query += "AND (is_confidential = FALSE OR (%s <> '' AND uploaded_by = %s)) "
        params += [own_uploader, own_uploader]
    if not include_pending:
        query += "AND pending_review = FALSE "
    return conn.execute(query + "ORDER BY id ASC", params).fetchall()


def count_restricted_documents(conn: Conn, complaint_ids: list[int]) -> dict[int, int]:
    rows = conn.execute(
        "SELECT complaint_id, COUNT(*) AS n FROM complaint_documents "
        "WHERE complaint_id = ANY(%s) AND (is_confidential OR pending_review) GROUP BY complaint_id",
        (complaint_ids,),
    ).fetchall()
    return {r["complaint_id"]: r["n"] for r in rows}


def upload_rights(conn: Conn, complaint_id: int) -> Row | None:
    """What decides who may add a file to the case."""
    return conn.execute(
        "SELECT complainant_user_id, (created_at > now() - interval '10 minutes') AS is_recent, upload_token_hash "
        "FROM complaints WHERE id = %s",
        (complaint_id,),
    ).fetchone()


def is_anonymous(conn: Conn, complaint_id: int) -> bool:
    return returned_row(conn.execute("SELECT is_anonymous FROM complaints WHERE id = %s", (complaint_id,)))["is_anonymous"]


def count_documents(conn: Conn, complaint_id: int) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) FROM complaint_documents WHERE complaint_id = %s", (complaint_id,)))[0]


def insert_document(conn: Conn, values: dict) -> None:
    insert_row(conn, "complaint_documents", values)


def document_to_download(conn: Conn, doc_id: int) -> Row | None:
    return conn.execute(
        "SELECT d.object_key, d.filename, d.content_type, d.is_confidential, c.complainant_user_id, c.complaint_number, "
        "       d.pending_review, d.uploaded_by "
        "FROM complaint_documents d JOIN complaints c ON c.id = d.complaint_id WHERE d.id = %s",
        (doc_id,),
    ).fetchone()


def lock_document(conn: Conn, complaint_id: int, doc_id: int) -> Row | None:
    return conn.execute(
        "SELECT is_confidential, filename, object_key, pending_review FROM complaint_documents "
        "WHERE id = %s AND complaint_id = %s FOR UPDATE",
        (doc_id, complaint_id),
    ).fetchone()


def review_document(conn: Conn, doc_id: int, is_confidential: bool) -> None:
    conn.execute(
        "UPDATE complaint_documents SET is_confidential = %s, pending_review = FALSE WHERE id = %s", (is_confidential, doc_id)
    )


def delete_document(conn: Conn, doc_id: int) -> None:
    conn.execute("DELETE FROM complaint_documents WHERE id = %s", (doc_id,))


def lock_files(conn: Conn, complaint_id: int) -> list[Row]:
    return conn.execute(
        "SELECT object_key, is_confidential, pending_review FROM complaint_documents WHERE complaint_id = %s FOR UPDATE", (complaint_id,)
    ).fetchall()


# ------------------------------------------------------------------ reinspections


def reinspection_rows(conn: Conn, complaint_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT id, complaint_id, inspect_date, inspector, outcome, notes, created_at "
        "FROM complaint_reinspections WHERE complaint_id = ANY(%s) ORDER BY id DESC",
        (complaint_ids,),
    ).fetchall()


def cases_with_a_date(conn: Conn, limit: int, offset: int) -> list[Row]:
    """Open cases that wait for a visit or a deadline, the earliest first."""
    return conn.execute(
        "SELECT id, complaint_number, subject_property_address, ordinance_section, "
        "       enforcement_stage, reinspection_date, nov_compliance_deadline, assigned_to, status "
        "FROM complaints "
        "WHERE status NOT IN ('resolved', 'dismissed') "
        "AND (reinspection_date <> '' OR nov_compliance_deadline <> '') "
        "ORDER BY LEAST(NULLIF(reinspection_date, ''), NULLIF(nov_compliance_deadline, '')) ASC NULLS LAST, id ASC "
        "LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def lock_dates(conn: Conn, complaint_id: int) -> Row | None:
    return conn.execute(
        "SELECT nov_compliance_deadline, reinspection_date, status FROM complaints WHERE id = %s FOR UPDATE", (complaint_id,)
    ).fetchone()


def insert_reinspection(conn: Conn, complaint_id: int, *, inspect_date: str, inspector: str, outcome: str, notes: str) -> None:
    conn.execute(
        "INSERT INTO complaint_reinspections (complaint_id, inspect_date, inspector, outcome, notes) "
        "VALUES (%s, %s, %s, %s, %s)",
        (complaint_id, inspect_date, inspector, outcome, notes),
    )


def schedule_visit(conn: Conn, complaint_id: int, inspect_date: str) -> None:
    conn.execute(
        "UPDATE complaints SET reinspection_date = %s, enforcement_stage = 'reinspection', updated_at = now() WHERE id = %s",
        (inspect_date, complaint_id),
    )


def extend_dates(conn: Conn, complaint_id: int, new_date: str) -> None:
    """Move whichever date the case is waiting on; leaving either behind keeps it overdue."""
    conn.execute(
        "UPDATE complaints SET "
        "nov_compliance_deadline = CASE WHEN nov_compliance_deadline <> '' THEN %s ELSE '' END, "
        "reinspection_date = CASE WHEN reinspection_date <> '' AND reinspection_date < %s THEN %s ELSE reinspection_date END, "  # harmless: a date equal to the new one already is the new one
        "updated_at = now() WHERE id = %s",
        (new_date, new_date, new_date, complaint_id),
    )


def close_as_compliant(conn: Conn, complaint_id: int, explanation: str) -> None:
    """Close the case. A resolution already written is kept; without one, ``explanation`` is the public one."""
    conn.execute(
        "UPDATE complaints SET status = 'resolved', enforcement_stage = 'closed', "
        "final_resolution = COALESCE(NULLIF(final_resolution, ''), %s), "
        "resolved_at = COALESCE(resolved_at, now()), updated_at = now() WHERE id = %s",
        (explanation, complaint_id),
    )


def return_to_reinspection(conn: Conn, complaint_id: int) -> None:
    conn.execute(
        "UPDATE complaints SET enforcement_stage = 'reinspection', updated_at = now() WHERE id = %s", (complaint_id,)
    )


def delete_reinspection(conn: Conn, complaint_id: int, reinspection_id: int) -> bool:
    return conn.execute(
        "DELETE FROM complaint_reinspections WHERE id = %s AND complaint_id = %s RETURNING id",
        (reinspection_id, complaint_id),
    ).fetchone() is not None


# ------------------------------------------------------------------ for other modules


def cases_at_address(conn: Conn, pattern: str) -> list[CodeCase]:
    """Cases whose address matches the regular expression, newest first."""
    rows = conn.execute(
        "SELECT id, complaint_number, subject_property_address, ordinance_section, "
        "       status, enforcement_stage, nov_compliance_deadline, reinspection_date, "
        "       citation_amount_cents, conduct_description, created_at "
        "FROM complaints WHERE subject_property_address ~* %s ORDER BY id DESC",
        (pattern,),
    ).fetchall()
    return [CodeCase(*r) for r in rows]


def case_totals(conn: Conn, today: date) -> CaseTotals:
    rows = conn.execute("SELECT status, nov_compliance_deadline, reinspection_date FROM complaints").fetchall()
    still_open = [r for r in rows if r["status"] not in ("resolved", "dismissed")]
    day = today.isoformat()
    overdue = sum(
        1 for r in still_open
        if (r["nov_compliance_deadline"] and r["nov_compliance_deadline"] < day)
        or (r["reinspection_date"] and r["reinspection_date"] < day)
    )
    return CaseTotals(total=len(rows), open=len(still_open), overdue=overdue)


def open_cases_by_address(conn: Conn) -> dict[str, int]:
    """How many cases are open at each address, in small letters."""
    rows = conn.execute(
        "SELECT subject_property_address FROM complaints WHERE status NOT IN ('resolved','dismissed')"
    ).fetchall()
    return dict(Counter(r["subject_property_address"].lower() for r in rows if r["subject_property_address"]))


CODE_CASES = CodeCases(at_address=cases_at_address, totals=case_totals, open_by_address=open_cases_by_address)


def claim_by_email(conn: Conn, *, complaint_id: int | None = None, user_id: int | None = None) -> None:
    """Give a resident the complaints filed signed out with their email address.

    Only an address the resident has verified counts, and no two accounts share one. An anonymous complaint
    keeps no address. Pass a complaint after it is filed, or a user after they verify their address.
    """
    conn.execute(
        "UPDATE complaints c SET complainant_user_id = u.id, complainant_username = u.username FROM users u "
        "WHERE c.complainant_user_id IS NULL AND TRIM(c.complainant_email) <> '' "
        "AND LOWER(TRIM(u.email)) = LOWER(TRIM(c.complainant_email)) "
        "AND u.role = 'applicant' AND u.is_active = TRUE AND u.email_verified = TRUE "
        "AND (%s::bigint IS NULL OR c.id = %s) AND (%s::bigint IS NULL OR u.id = %s)",
        (complaint_id, complaint_id, user_id, user_id),
    )
