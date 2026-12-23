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

"""General-purpose Standalone Custom Forms & Opinion Polls module."""
import hashlib
import io
import json
import re
import threading
import time
from typing import Any, Literal


from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from psycopg import sql
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field, field_validator

from .dates import parse_optional_date
from .blog_utils import validate_email_field, validate_optional_email

from .audit import record_audit
from .auth.sessions import current_user, db_user_id, require_permission
from .auth.config import is_demo_mode, require_not_demo_mode
from .civic_time import city_today
from .csv_utils import safe_csv_writer
from .db import pool
from .field_errors import field_error
from .registry import require_public_card_enabled
from .slugs import slugify
from .mail import send_notification_email
from .tenancy import get_current_tenant_slug
from .locks import AdvisoryLock
from . import mail, subscriptions
from .rate_limit import check_form_forward_email_rate_limit, check_public_confirm_email_rate_limit
from .pdf.ua import esc, kv_table_html, render_pdf_ua
from .paging import cut_page

SCHEMA = """
CREATE TABLE IF NOT EXISTS city_forms (
    id                BIGSERIAL PRIMARY KEY,
    slug              TEXT NOT NULL UNIQUE,
    title             TEXT NOT NULL,
    form_kind         TEXT NOT NULL DEFAULT 'form',
    description       TEXT NOT NULL DEFAULT '',
    fields            JSONB NOT NULL DEFAULT '[]'::jsonb,
    allow_anonymous   BOOLEAN NOT NULL DEFAULT TRUE,
    show_poll_results BOOLEAN NOT NULL DEFAULT TRUE,
    closes_at         DATE,
    forward_emails    TEXT NOT NULL DEFAULT '',
    is_public         BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order        INTEGER NOT NULL DEFAULT 0,
    created_by        TEXT NOT NULL DEFAULT '',
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE city_forms ADD COLUMN IF NOT EXISTS forward_emails TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS city_form_submissions (
    id              BIGSERIAL PRIMARY KEY,
    form_id         BIGINT NOT NULL REFERENCES city_forms(id) ON DELETE CASCADE,
    submitter_name  TEXT NOT NULL DEFAULT '',
    submitter_email TEXT NOT NULL DEFAULT '',
    responses       JSONB NOT NULL DEFAULT '{}'::jsonb,
    status          TEXT NOT NULL DEFAULT 'new',
    staff_notes     TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE city_form_submissions ADD COLUMN IF NOT EXISTS voter_user_key TEXT NOT NULL DEFAULT '';
ALTER TABLE city_form_submissions ADD COLUMN IF NOT EXISTS voter_email_key TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS city_form_subs_form_idx ON city_form_submissions(form_id, id DESC);
"""

_SEED_FORMS: list[dict[str, Any]] = [
    {
        "slug": "commission-application",
        "title": "Board, Commission & Volunteer Application",
        "form_kind": "form",
        "description": "Apply to serve on a city board, advisory commission, or volunteer committee.",
        "sort_order": 1,
        "fields": [
            {
                "key": "board_choice",
                "section": "Application Details",
                "label": "Which board, commission, or role are you applying for?",
                "type": "select",
                "required": True,
                "options": [
                    "Planning Commission",
                    "Parks & Trails Committee",
                    "Finance & Budget Advisory",
                    "Election Judge / Volunteer",
                    "Other / General Volunteer",
                ],
            },
            {
                "key": "qualifications",
                "section": "Application Details",
                "label": "Background, skills, or reason for interest",
                "type": "textarea",
                "required": True,
            },
            {
                "key": "prior_experience",
                "section": "Application Details",
                "label": "Have you previously served on a city board or community committee?",
                "type": "yes_no_explain",
                "required": False,
            },
        ],
    },
    {
        "slug": "house-watch",
        "title": "Vacation / House Watch Request",
        "form_kind": "form",
        "description": "Notify city staff or public safety when your residence will be unoccupied.",
        "sort_order": 2,
        "fields": [
            {
                "key": "property_address",
                "section": "Residence & Dates",
                "label": "Property Address",
                "type": "text",
                "required": True,
            },
            {
                "key": "departure_date",
                "section": "Residence & Dates",
                "label": "Departure Date",
                "type": "date",
                "required": True,
            },
            {
                "key": "return_date",
                "section": "Residence & Dates",
                "label": "Return Date",
                "type": "date",
                "required": True,
            },
            {
                "key": "emergency_contact",
                "section": "Emergency & Property Notes",
                "label": "Local emergency contact (name & phone)",
                "type": "text",
                "required": True,
            },
            {
                "key": "vehicles_notes",
                "section": "Emergency & Property Notes",
                "label": "Vehicles in driveway, lights on timers, or keyholder notes",
                "type": "textarea",
                "required": False,
            },
        ],
    },
    {
        "slug": "data-request",
        "title": "Public Data / Records Request",
        "form_kind": "form",
        "description": "Submit a formal request for municipal public records or government data.",
        "sort_order": 3,
        "fields": [
            {
                "key": "records_requested",
                "section": "Request Details",
                "label": "Describe the records or data you are requesting",
                "type": "textarea",
                "required": True,
            },
            {
                "key": "delivery_format",
                "section": "Request Details",
                "label": "Preferred delivery method",
                "type": "radio",
                "required": True,
                "options": [
                    "Electronic / PDF via Email",
                    "In-Person Inspection at City Hall",
                    "Paper Copies (standard copy fees may apply)",
                ],
            },
        ],
    },
    {
        "slug": "park-priorities-poll",
        "title": "Community Poll: 2026 Park & Trail Priorities",
        "form_kind": "poll",
        "description": "Share your top priority for city park and trail investments this year.",
        "sort_order": 4,
        "fields": [
            {
                "key": "top_priority",
                "section": "Cast Your Vote",
                "label": "Which park or trail improvement should the city prioritize first?",
                "type": "radio",
                "required": True,
                "options": [
                    "Playground Equipment Upgrades",
                    "Trail Repaving & Lighting",
                    "Beach / Lakefront Improvements",
                    "Dog Park / Open Space",
                ],
            },
            {
                "key": "comments",
                "section": "Cast Your Vote",
                "label": "Additional comments (optional)",
                "type": "textarea",
                "required": False,
            },
        ],
    },
]


def _insert_seed_form(conn: Any, item: dict[str, Any]) -> None:
    conn.execute(
        "INSERT INTO city_forms "
        "(slug, title, form_kind, description, fields, sort_order, created_by) "
        "VALUES (%s, %s, %s, %s, %s::jsonb, %s, 'system') "
        "ON CONFLICT (slug) DO NOTHING",
        (
            item["slug"],
            item["title"],
            item["form_kind"],
            item["description"],
            json.dumps(item["fields"]),
            item["sort_order"],
        ),
    )


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.FORMS_SCHEMA,))
        conn.execute(SCHEMA)
        existing_cnt = conn.execute("SELECT COUNT(*) FROM city_forms").fetchone()[0]
        if is_demo_mode() and existing_cnt == 0:
            for item in _SEED_FORMS:
                _insert_seed_form(conn, item)


router = APIRouter(prefix="/api/forms", tags=["forms"])

_VALID_FIELD_TYPES = {"text", "textarea", "number", "date", "select", "radio", "yes_no_explain", "impervious_table"}


_MAX_FORM_FIELDS_BYTES = 64 * 1024


def clean_fields(fields: list[dict[str, Any]] | None) -> list[dict[str, Any]]:  # noqa: C901, PLR0912
    if not isinstance(fields, list):
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(fields):
        if not isinstance(raw, dict):
            continue
        label = str(raw.get("label") or "").strip()[:200]
        if not label:
            continue
        raw_key = str(raw.get("key") or "").strip().lower()
        key = "".join(c if (c.isalnum() or c == "_") else "_" for c in raw_key).strip("_")[:64]
        if not key:
            key = "".join(c if (c.isalnum() or c == "_") else "_" for c in label.lower()).strip("_")[:40] or f"field_{idx + 1}"
        if key in seen:
            key = f"{key}_{idx + 1}"
        seen.add(key)
        ftype = str(raw.get("type") or "text").strip()
        if ftype not in _VALID_FIELD_TYPES:
            ftype = "text"
        item: dict[str, Any] = {
            "key": key,
            "section": str(raw.get("section") or "").strip()[:120],
            "label": label,
            "type": ftype,
            "required": bool(raw.get("required", False)),
            "help_text": str(raw.get("help_text") or "").strip()[:1000],
        }
        if ftype in ("select", "radio"):
            opts = raw.get("options")
            if isinstance(opts, str):
                opts = [o.strip()[:200] for o in opts.splitlines() if o.strip()][:100]
            elif isinstance(opts, list):
                opts = [str(o).strip()[:200] for o in opts if str(o).strip()][:100]
            else:
                opts = []
            item["options"] = opts
        if ftype == "impervious_table":
            rows = raw.get("rows")
            item["rows"] = [str(r).strip()[:200] for r in rows if str(r).strip()][:100] if isinstance(rows, list) else []
        out.append(item)
    if len(json.dumps(out).encode("utf-8")) > _MAX_FORM_FIELDS_BYTES:
        raise HTTPException(status_code=413, detail="Form fields definition exceeds 64 KB limit")
    return out


def _compute_poll_results(conn, form_id: int, fields: list[dict[str, Any]]) -> dict:
    total = int(
        conn.execute(
            "SELECT COUNT(*) FROM city_form_submissions WHERE form_id = %s",
            (form_id,),
        ).fetchone()[0]
        or 0
    )
    tallies: dict[str, dict[str, int]] = {}
    labels: dict[str, str] = {}
    for f in fields:
        if f.get("type") in ("radio", "select") and isinstance(f.get("options"), list):
            tallies[f["key"]] = {opt: 0 for opt in f["options"]}
            labels[f["key"]] = str(f.get("label") or f["key"])
    if total > 0 and tallies:
        keys = list(tallies.keys())
        agg_rows = conn.execute(
            "SELECT kv.key, BTRIM(COALESCE(kv.value, '')) AS answer, COUNT(*) AS votes "
            "FROM city_form_submissions s, LATERAL jsonb_each_text(s.responses) AS kv(key, value) "
            "WHERE s.form_id = %s AND jsonb_typeof(s.responses) = 'object' AND kv.key = ANY(%s) "
            "GROUP BY kv.key, BTRIM(COALESCE(kv.value, ''))",
            (form_id, keys),
        ).fetchall()
        for r in agg_rows:
            k, ans, cnt = r["key"], r["answer"], r["votes"]
            counts = tallies.get(k)
            if counts is not None and ans in counts:
                counts[ans] = int(cnt)
    return {"total_votes": total, "tallies": tallies, "labels": labels}


def _row_to_form(r, sub_count: int = 0, poll_results: dict | None = None, include_staff: bool = False) -> dict:
    out = {
        "id": r["id"],
        "slug": r["slug"],
        "title": r["title"],
        "form_kind": r["form_kind"],
        "description": r["description"],
        "fields": list(r["fields"]) if isinstance(r["fields"], list) else [],
        "allow_anonymous": bool(r["allow_anonymous"]),
        "show_poll_results": bool(r["show_poll_results"]),
        "closes_at": r["closes_at"].isoformat() if r["closes_at"] else None,
        "is_public": bool(r["is_public"]),
        "sort_order": r["sort_order"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "submission_count": sub_count,
        "poll_results": poll_results,
    }
    if include_staff:
        out["created_by"] = r["created_by"]
        out["forward_emails"] = r["forward_emails"] or ""
    return out


_FORM_COLS = (
    "id, slug, title, form_kind, description, fields, allow_anonymous, "
    "show_poll_results, closes_at, is_public, sort_order, created_by, created_at, updated_at, forward_emails"
)


_MAX_FORWARD_EMAILS = 10


def parse_and_validate_forward_emails(raw: str, *, strict: bool = True) -> list[str]:
    text = raw or ""
    if any((ord(c) < 32 and c != "\n") or c == "\x7f" for c in text):
        if strict:
            raise ValueError("Forwarding emails contain invalid control characters")
        return []
    tokens = [tok.strip() for tok in re.split(r"[,;\n]+", text) if tok.strip()]
    if strict and len(tokens) > _MAX_FORWARD_EMAILS:
        raise ValueError(f"Forwarding emails may contain at most {_MAX_FORWARD_EMAILS} addresses")
    cleaned: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        try:
            valid = validate_optional_email(tok)
        except ValueError:
            if strict:
                raise
            continue
        if valid and valid.lower() not in seen:
            seen.add(valid.lower())
            cleaned.append(valid)
            if len(cleaned) >= _MAX_FORWARD_EMAILS:
                break
    return cleaned


def normalize_forward_emails(raw: str) -> str:
    return ", ".join(parse_and_validate_forward_emails(raw, strict=True))


class FormIn(BaseModel):
    title: str = Field(..., max_length=200)
    slug: str = Field("", max_length=100)
    form_kind: Literal["form", "poll"] = "form"
    description: str = Field("", max_length=5000)
    fields: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    allow_anonymous: bool = True
    show_poll_results: bool = True
    closes_at: str | None = Field(None, max_length=32)
    is_public: bool = True
    sort_order: int = 0
    forward_emails: str = Field("", max_length=2000)

    @field_validator("forward_emails")
    @classmethod
    def _validate_forward_emails(cls, v: str) -> str:
        return normalize_forward_emails(v)


class FormPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    form_kind: Literal["form", "poll"] | None = None
    description: str | None = Field(None, max_length=5000)
    fields: list[dict[str, Any]] | None = Field(None, max_length=100)
    allow_anonymous: bool | None = None
    show_poll_results: bool | None = None
    closes_at: str | None = Field(None, max_length=32)
    is_public: bool | None = None
    sort_order: int | None = None
    forward_emails: str | None = Field(None, max_length=2000)

    @field_validator("forward_emails")
    @classmethod
    def _validate_forward_emails(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return normalize_forward_emails(v)


_MAX_FORM_RESPONSES_BYTES = 64 * 1024
_MAX_FORM_RESPONSE_KEYS = 100


class FormSubmitIn(BaseModel):
    submitter_name: str = Field("", max_length=160)
    submitter_email: str = Field("", max_length=200)
    responses: dict[str, Any] = Field(default_factory=dict, max_length=_MAX_FORM_RESPONSE_KEYS)

    _validate_email = field_validator("submitter_email")(validate_email_field)


class SubmissionPatch(BaseModel):
    status: Literal["new", "reviewed", "archived"] | None = None
    staff_notes: str | None = Field(None, max_length=5000)


@router.get("/public", dependencies=[Depends(require_public_card_enabled("forms"))])
def list_public_forms():
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM city_forms "
                "WHERE is_public = TRUE AND (closes_at IS NULL OR closes_at >= %s) "
                "ORDER BY sort_order ASC, id ASC"
            ).format(sql.SQL(_FORM_COLS)),
            (city_today(conn),),
        ).fetchall()
        out = []
        for r in rows:
            fields = list(r["fields"]) if isinstance(r["fields"], list) else []
            poll_res = _compute_poll_results(conn, r["id"], fields) if (r["form_kind"] == "poll" and r["show_poll_results"]) else None
            out.append(_row_to_form(r, poll_results=poll_res))
        return out


def _format_response_value(val: Any) -> str:
    if isinstance(val, dict):
        if "answer" in val or "explanation" in val:
            return f"{val.get('answer', '')}: {val.get('explanation', '')}".strip(": ")
        return json.dumps(val)
    if isinstance(val, list):
        return json.dumps(val)
    return str(val if val is not None else "")


_MAX_SUBMISSIONS_PER_FORM = 10000
_FORM_NOTIFY_COOLDOWN_SECONDS = 300.0
_FORM_NOTIFY_LAST: dict[tuple[str, int], float] = {}
_FORM_NOTIFY_LOCK = threading.Lock()


def _should_send_form_notification(form_id: int) -> bool:
    now = time.monotonic()
    key = (get_current_tenant_slug() or "default", form_id)
    with _FORM_NOTIFY_LOCK:
        last = _FORM_NOTIFY_LAST.get(key)
        if last is not None and now - last < _FORM_NOTIFY_COOLDOWN_SECONDS:
            return False
        _FORM_NOTIFY_LAST[key] = now
        return True


def _voter_key(form_id: int, kind: str, value: str) -> str:
    """Per-poll key that recognises a repeat vote without storing who voted next to the answers."""
    return hashlib.sha256(f"poll:{form_id}:{kind}:{value}".encode()).hexdigest() if value else ""


def _mail_is_configured(conn) -> bool:
    return subscriptions.get_smtp_config(conn) is not None


def _check_poll_voter(conn, form_id: int, allow_anonymous: bool, user: dict | None) -> tuple[str, str]:
    """Return the (account, verified email) keys for a poll response, refusing a second one. Lock the form row first.

    Without sign-in we cannot tell visitors apart, so polls that accept anonymous responses are informal.
    """
    uid = db_user_id(user)
    email = (user.get("email") or "").strip().lower() if (user and user.get("email_verified")) else ""
    if not allow_anonymous:
        if not uid:
            raise HTTPException(status_code=401, detail="Sign in to vote in this poll")
        if user.get("role") == "applicant" and not email and _mail_is_configured(conn):
            raise HTTPException(status_code=403, detail="Verify your email address under My Account before voting in this poll")
    if not uid or is_demo_mode():
        return "", ""
    user_key = _voter_key(form_id, "user", str(uid))
    email_key = _voter_key(form_id, "email", email)
    voted = conn.execute(
        "SELECT 1 FROM city_form_submissions "
        "WHERE form_id = %s AND (voter_user_key = %s OR (%s <> '' AND voter_email_key = %s)) LIMIT 1",
        (form_id, user_key, email_key, email_key),
    ).fetchone()
    if voted:
        raise HTTPException(status_code=409, detail="You have already voted in this poll")
    return user_key, email_key


@router.post("/public/{form_id}/submit", status_code=201, dependencies=[Depends(require_public_card_enabled("forms"))])
def submit_public_form(form_id: int, body: FormSubmitIn, request: Request):  # noqa: C901, PLR0912, PLR0915
    user = current_user(request)
    with pool.connection() as conn, conn.transaction():
        f_row = conn.execute(
            sql.SQL(
                "SELECT {} FROM city_forms "
                "WHERE id = %s AND is_public = TRUE AND (closes_at IS NULL OR closes_at >= %s) "
                "FOR UPDATE"
            ).format(sql.SQL(_FORM_COLS)),
            (form_id, city_today(conn)),
        ).fetchone()
        if not f_row:
            raise HTTPException(status_code=404, detail="Form or poll not found or closed")
        fields = list(f_row["fields"]) if isinstance(f_row["fields"], list) else []
        allow_anon = bool(f_row["allow_anonymous"])
        sname = body.submitter_name.strip()
        semail = body.submitter_email.strip()
        voter_user_key = voter_email_key = ""
        if f_row["form_kind"] == "poll":
            voter_user_key, voter_email_key = _check_poll_voter(conn, form_id, allow_anon, user)
        elif not allow_anon and (not sname or not semail):
            missing = [f for f, v in (("submitter_name", sname), ("submitter_email", semail)) if not v]
            raise field_error("Name and email are required for this form", *missing)

        raw_resp = body.responses if isinstance(body.responses, dict) else {}
        if len(raw_resp) > _MAX_FORM_RESPONSE_KEYS:
            raise HTTPException(status_code=400, detail="Too many response fields")
        if len(json.dumps(raw_resp).encode("utf-8")) > _MAX_FORM_RESPONSES_BYTES:
            raise HTTPException(status_code=413, detail="Form submission payload exceeds 64 KB limit")
        allowed_fields = {fld["key"]: fld for fld in fields if isinstance(fld, dict) and fld.get("key")}
        resp: dict[str, Any] = {}
        for k, v in raw_resp.items():
            if k not in allowed_fields:
                continue
            fld = allowed_fields[k]
            ftype = fld.get("type")
            if ftype == "yes_no_explain":
                if v is not None and not isinstance(v, dict):
                    raise field_error(f"Invalid value type for '{fld.get('label', k)}'", ("responses", k))
            elif ftype == "impervious_table":
                if v is not None and not isinstance(v, (dict, list)):
                    raise field_error(f"Invalid value type for '{fld.get('label', k)}'", ("responses", k))
            elif v is not None and isinstance(v, (dict, list)):
                raise field_error(f"Invalid value type for '{fld.get('label', k)}'", ("responses", k))
            if ftype in ("select", "radio"):
                opts = fld.get("options") or []
                val_str = str(v or "").strip()
                if val_str and opts and val_str not in opts:
                    raise field_error(f"Invalid option for '{fld.get('label', k)}'", ("responses", k))
            resp[k] = v
        cnt_row = conn.execute(
            "SELECT COUNT(*) FROM city_form_submissions WHERE form_id = %s",
            (form_id,),
        ).fetchone()
        sub_cnt = int(cnt_row[0] or 0) if cnt_row else 0
        if sub_cnt >= _MAX_SUBMISSIONS_PER_FORM:
            raise HTTPException(status_code=429, detail="Submission limit reached for this form")
        serialized_resp = json.dumps(resp)
        for fld in fields:
            if not fld.get("required"):
                continue
            val = resp.get(fld["key"])
            if fld.get("type") == "yes_no_explain":
                ans = str(val.get("answer") or "").strip().lower() if isinstance(val, dict) else ""
                exp = str(val.get("explanation") or "").strip() if isinstance(val, dict) else ""
                if ans not in ("yes", "no") or not exp:
                    raise field_error(f"'{fld['label']}' requires Yes/No and explanation", ("responses", fld["key"]))
            elif not str(val or "").strip():
                raise field_error(f"'{fld['label']}' is required", ("responses", fld["key"]))

        s_row = conn.execute(
            "INSERT INTO city_form_submissions (form_id, submitter_name, submitter_email, responses, voter_user_key, voter_email_key) "
            "VALUES (%s, %s, %s, %s::jsonb, %s, %s) RETURNING id, created_at",
            (form_id, sname, semail, serialized_resp, voter_user_key, voter_email_key),
        ).fetchone()
        poll_res = _compute_poll_results(conn, form_id, fields) if (f_row["form_kind"] == "poll" and f_row["show_poll_results"]) else None
        if _should_send_form_notification(form_id):
            send_notification_email(
                "forms_submitted",
                f"[DocketHall] New Submission: {f_row['title']}",
                f"A new response was submitted for '{f_row['title']}' by {sname or 'Anonymous'}.",
                link_path="/app#forms-manage",
                request=request,
                conn=conn,
            )
        fwd_raw = (f_row["forward_emails"] or "").strip() if len(f_row) > 14 else ""
        fwd_recipients = parse_and_validate_forward_emails(fwd_raw, strict=False)
        if fwd_recipients and check_form_forward_email_rate_limit(form_id):
            lines = [
                f"Form: {f_row['title']}",
                f"Submission ID: #{s_row['id']}",
                f"Submitted By: {sname or 'Anonymous'}" + (f" ({semail})" if semail else ""),
                "",
                "Responses:",
            ]
            for fld in fields:
                val = _format_response_value(resp.get(fld["key"], ""))
                lines.append(f"- {fld.get('label', fld['key'])}: {val}")
            mail.send_direct_email(
                fwd_recipients,
                f"[DocketHall] Form Submission: {f_row['title']} (#{s_row['id']})",
                "\n".join(lines),
                link_path="/app#forms-manage",
                request=request,
                conn=conn,
            )
        if semail and "@" in semail and check_public_confirm_email_rate_limit(semail):
            mail.send_direct_email(
                [semail],
                f"[DocketHall] Confirmation: {f_row['title']}",
                f"Hello,\n\nThank you for submitting '{f_row['title']}'. Your confirmation ID is #{s_row['id']}.",
                link_path="/#forms",
                request=request,
                conn=conn,
            )

    return {
        "id": s_row["id"],
        "form_id": form_id,
        "created_at": s_row["created_at"].isoformat() if s_row["created_at"] else None,
        "poll_results": poll_res,
    }


@router.get("")
def list_all_forms(_: dict = Depends(require_permission("forms.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM city_forms ORDER BY sort_order ASC, id ASC").format(
                sql.SQL(_FORM_COLS)
            )
        ).fetchall()
        cnt_rows = conn.execute(
            "SELECT form_id, COUNT(*) AS submissions FROM city_form_submissions GROUP BY form_id"
        ).fetchall()
        counts = {r["form_id"]: r["submissions"] for r in cnt_rows}
        out = []
        for r in rows:
            fields = list(r["fields"]) if isinstance(r["fields"], list) else []
            poll_res = _compute_poll_results(conn, r["id"], fields) if r["form_kind"] == "poll" else None
            out.append(_row_to_form(r, sub_count=counts.get(r["id"], 0), poll_results=poll_res, include_staff=True))
        return out


@router.post("", status_code=201)
def create_form(body: FormIn, user: dict = Depends(require_permission("forms.manage"))):
    require_not_demo_mode("Creating forms")
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title is required")
    base_slug = slugify(body.slug or title, "form", 60)
    fields = clean_fields(body.fields)
    closes = parse_optional_date(body.closes_at)
    with pool.connection() as conn:
        slug = base_slug
        row = None
        for _ in range(5):
            if conn.execute("SELECT 1 FROM city_forms WHERE slug = %s", (slug,)).fetchone():
                dated = f"{base_slug}-{int(city_today(conn).strftime('%m%d'))}"
                slug = dated
                n = 2
                while conn.execute("SELECT 1 FROM city_forms WHERE slug = %s", (slug,)).fetchone():
                    slug = f"{dated}-{n}"
                    n += 1
            try:
                with conn.transaction():
                    row = conn.execute(
                        sql.SQL(
                            "INSERT INTO city_forms "
                            "(slug, title, form_kind, description, fields, allow_anonymous, show_poll_results, closes_at, is_public, sort_order, created_by, forward_emails) "
                            "VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s) "
                            "RETURNING {}"
                        ).format(sql.SQL(_FORM_COLS)),
                        (
                            slug, title, body.form_kind, body.description.strip(), json.dumps(fields),
                            body.allow_anonymous, body.show_poll_results, closes, body.is_public, body.sort_order, user["username"],
                            body.forward_emails.strip(),
                        ),
                    ).fetchone()
                break
            except UniqueViolation:
                dated = f"{base_slug}-{int(city_today(conn).strftime('%m%d'))}"
                slug = f"{dated}-{n}" if "n" in locals() else dated
        if row is None:
            raise HTTPException(status_code=409, detail="Form slug already exists")
    record_audit(user["username"], "form.create", "city_forms", row["id"], f"Created form '{title}'")
    return _row_to_form(row, include_staff=True)


@router.patch("/{form_id}")
def update_form(form_id: int, body: FormPatch, user: dict = Depends(require_permission("forms.manage"))):
    require_not_demo_mode("Updating forms")
    fields = clean_fields(body.fields) if body.fields is not None else None
    if body.title is not None and not body.title.strip():
        raise HTTPException(status_code=400, detail="Form title cannot be empty")
    closes = parse_optional_date(body.closes_at)
    clear_closes = "closes_at" in body.model_fields_set and closes is None
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL(
                "UPDATE city_forms SET "
                "title = COALESCE(%s, title), "
                "form_kind = COALESCE(%s, form_kind), "
                "description = COALESCE(%s, description), "
                "fields = COALESCE(%s::jsonb, fields), "
                "allow_anonymous = COALESCE(%s, allow_anonymous), "
                "show_poll_results = COALESCE(%s, show_poll_results), "
                "closes_at = CASE WHEN %s THEN NULL ELSE COALESCE(%s, closes_at) END, "
                "is_public = COALESCE(%s, is_public), "
                "sort_order = COALESCE(%s, sort_order), "
                "forward_emails = COALESCE(%s, forward_emails), "
                "updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_FORM_COLS)),
            (
                body.title.strip() if body.title is not None else None,
                body.form_kind,
                body.description.strip() if body.description is not None else None,
                json.dumps(fields) if fields is not None else None,
                body.allow_anonymous,
                body.show_poll_results,
                clear_closes,
                closes,
                body.is_public,
                body.sort_order,
                body.forward_emails.strip() if body.forward_emails is not None else None,
                form_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Form not found")
    record_audit(user["username"], "form.update", "city_forms", form_id, f"Updated form #{form_id}")
    return _row_to_form(row, include_staff=True)


@router.delete("/{form_id}")
def delete_form(form_id: int, user: dict = Depends(require_permission("forms.manage"))):
    require_not_demo_mode("Deleting forms")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM city_forms WHERE id = %s RETURNING id, title", (form_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Form not found")
    record_audit(user["username"], "form.delete", "city_forms", form_id, f"Deleted form #{form_id}: {row['title']}")
    return {"deleted": True, "id": form_id}


@router.get("/{form_id}/submissions")
def list_form_submissions(
    response: Response,
    form_id: int,
    limit: int = Query(300, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("forms.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, form_id, submitter_name, submitter_email, responses, status, staff_notes, created_at "
            "FROM city_form_submissions WHERE form_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
            (form_id, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [
        {
            "id": r["id"],
            "form_id": r["form_id"],
            "submitter_name": r["submitter_name"],
            "submitter_email": r["submitter_email"],
            "responses": dict(r["responses"]) if isinstance(r["responses"], dict) else {},
            "status": r["status"],
            "staff_notes": r["staff_notes"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        }
        for r in rows
    ]


@router.patch("/submissions/{sub_id}")
def update_submission(sub_id: int, body: SubmissionPatch, user: dict = Depends(require_permission("forms.manage"))):
    require_not_demo_mode("Updating form submissions")
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE city_form_submissions SET "
            "status = COALESCE(%s, status), "
            "staff_notes = COALESCE(%s, staff_notes) "
            "WHERE id = %s RETURNING id, status, staff_notes",
            (body.status, body.staff_notes.strip() if body.staff_notes is not None else None, sub_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Submission not found")
    record_audit(user["username"], "form.submission_update", "form_submission", str(sub_id), f"Updated submission #{sub_id} (status={row['status']})")
    return {"id": row["id"], "status": row["status"], "staff_notes": row["staff_notes"]}


@router.get("/{form_id}/submissions.csv")
def export_submissions_csv(form_id: int, user: dict = Depends(require_permission("forms.manage"))):
    with pool.connection() as conn:
        f_row = conn.execute("SELECT title, fields FROM city_forms WHERE id = %s", (form_id,)).fetchone()
        if not f_row:
            raise HTTPException(status_code=404, detail="Form not found")
        fields = list(f_row["fields"]) if isinstance(f_row["fields"], list) else []
        rows = conn.execute(
            "SELECT id, submitter_name, submitter_email, responses, status, created_at "
            "FROM city_form_submissions WHERE form_id = %s ORDER BY id DESC LIMIT 10000",
            (form_id,),
        ).fetchall()

    valid_fields = [f for f in fields if isinstance(f, dict) and f.get("key")]
    keys = [f["key"] for f in valid_fields]
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow(["ID", "Submitted", "Name", "Email", "Status", *[f.get("label", f["key"]) for f in valid_fields]])
    for r in rows:
        resp = r["responses"] if isinstance(r["responses"], dict) else {}
        vals = []
        for k in keys:
            vals.append(_format_response_value(resp.get(k, "")))
        w.writerow([r["id"], r["created_at"].isoformat() if r["created_at"] else "", r["submitter_name"], r["submitter_email"], r["status"], *vals])
    record_audit(
        user["username"],
        "form.submissions_export",
        "city_forms",
        str(form_id),
        f"Exported {len(rows)} submission(s) CSV for '{f_row['title']}'",
    )
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="form-{form_id}-submissions.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/submissions/{sub_id}/pdf")
def get_submission_pdf(sub_id: int, user: dict = Depends(require_permission("forms.manage"))):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT s.id, s.submitter_name, s.submitter_email, s.responses, s.status, s.created_at, "
            "       f.title, f.form_kind, f.fields "
            "FROM city_form_submissions s JOIN city_forms f ON f.id = s.form_id WHERE s.id = %s",
            (sub_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Submission not found")
    resp = dict(row["responses"]) if isinstance(row["responses"], dict) else {}
    fields = list(row["fields"]) if isinstance(row["fields"], list) else []
    label_map = {f["key"]: f.get("label") or f["key"] for f in fields if isinstance(f, dict) and f.get("key")}

    meta_rows = [
        ("Submitter", row["submitter_name"] or "Anonymous"),
        ("Email", row["submitter_email"] or "—"),
        ("Submitted At", row["created_at"].isoformat() if row["created_at"] else "—"),
    ]
    ordered_keys = [k for k in label_map if k in resp] + [k for k in resp if k not in label_map]
    response_rows = []
    for k in ordered_keys:
        lbl = label_map.get(k, k.replace("_", " ").title())
        val = resp.get(k)
        if isinstance(val, dict):
            if "answer" in val:
                txt = f"{str(val.get('answer') or '—').upper()} — {val.get('explanation') or ''}".strip(" —")
            else:
                txt = json.dumps(val)
        else:
            txt = str(val or "—")
        response_rows.append((str(lbl), txt))
    body = (
        f"<h1>{esc(row['title'])}</h1>"
        f'<p class="meta">Submission #{sub_id} · Status: <strong>{esc(row['status'])}</strong></p>'
        f"{kv_table_html(meta_rows, caption='Submission Details')}"
        "<h2>Submitted Responses</h2>"
        f"{kv_table_html(response_rows) if response_rows else '<p>No responses recorded.</p>'}"
    )
    pdf_bytes = render_pdf_ua(f"{row['title']} — Submission #{sub_id}", body)
    record_audit(
        user["username"],
        "form.submission_pdf",
        "form_submission",
        str(sub_id),
        f"Exported submission #{sub_id} PDF for '{row['title']}'",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="submission-{sub_id}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def form_submission_items(cur) -> list[dict]:
    """Unreviewed form submissions, for the notification bell."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT s.id, s.form_id, f.title, s.submitter_name, s.submitter_email, s.created_at
        FROM city_form_submissions s
        JOIN city_forms f ON f.id = s.form_id
        WHERE s.status = 'new'
        ORDER BY s.id DESC
        LIMIT 20
        """
    )
    for r in cur.fetchall():
        sub_id, fid, ftitle = r["id"], r["form_id"], r["title"]
        sname, semail, created_at = r["submitter_name"], r["submitter_email"], r["created_at"]
        who = (sname or "").strip() or (semail or "").strip() or "resident"
        items.append({
            "key": f"form-sub-{sub_id}",
            "category": "forms",
            "badge": "Form Submission",
            "severity": "action",
            "title": ftitle,
            "detail": f"Submitted by {who} — ready for review.",
            "route": f"#forms-manage/{fid}/submissions",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
