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

"""Sending printed statements through a print-and-mail service."""

import base64
from collections.abc import Mapping
import hashlib
import hmac
import json
import logging
import re
import time
import urllib.request
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from psycopg import sql

from ... import http_client
from ...answers import PublicAnswer
from ...audit import record_audit
from ...auth.config import is_demo_mode, require_not_demo_mode
from ...crypto import decrypt_config_secrets, decrypt_secret
from ...db import pool
from ...env import constant_time_equal, read_env_or_file
from ...integration_queries import saved_providers
from ...payments import _BILL_COLS, online_pay_base, render_utility_statement_pdf, row_to_bill
from ...pdf_accessibility.status import other_format_html
from ...payments.bill_queries import claim_for_mailing, mark_mailed, mark_mailing_failed, record_mail_progress
from ...tenancy import is_multi_tenant
from .common import require_utilities_staff
from ...rows import Conn


logger = logging.getLogger(__name__)
router = APIRouter()

_MAX_PRINT_MAIL_RESP_BYTES = 1024 * 1024


_MAX_PRINT_MAIL_ERR_BYTES = 65536


_CSZ_RE = re.compile(r"^(.+?),\s*([A-Za-z]{2})\s+(\d{5}(?:-\d{4})?)$")


def _parse_city_state_zip(line2: str) -> tuple[str, str, str]:
    s = (line2 or "").strip()
    if not s:
        return "", "", ""
    m = _CSZ_RE.match(s)
    if m:
        return m.group(1).strip(), m.group(2).upper(), m.group(3).strip()
    return "", "", ""


def _resolve_bill_mailing_address(conn: Conn, bill: dict) -> tuple[dict | None, str]:
    """Return (structured_to_dict, skip_reason) for a utility bill."""
    if bill.get("mail_job_id") or (bill.get("mail_status") or "").strip().lower() in (
        "sending",
        "mailed",
        "in_transit",
        "delivered",
    ):
        return None, "already_mailed"
    meta = bill.get("statement_meta") or {}
    acct_num = (bill.get("account_number") or "").strip().upper()
    acct_row = None
    if acct_num:
        acct_row = conn.execute(
            "SELECT mailing_address_line1, mailing_address_line2, mailing_city, mailing_state, mailing_zip, paperless_only "
            "FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)",
            (acct_num,),
        ).fetchone()
    paperless = bool(meta.get("paperless_only")) or bool(acct_row and acct_row["paperless_only"])
    if paperless:
        return None, "paperless"
    line1 = (meta.get("mailing_address_line1") or (acct_row["mailing_address_line1"] if acct_row else "") or "").strip()
    line2 = (meta.get("mailing_address_line2") or (acct_row["mailing_address_line2"] if acct_row else "") or "").strip()
    city = (meta.get("mailing_city") or (acct_row["mailing_city"] if acct_row else "") or "").strip()
    state = (meta.get("mailing_state") or (acct_row["mailing_state"] if acct_row else "") or "").strip()
    zip_code = (meta.get("mailing_zip") or (acct_row["mailing_zip"] if acct_row else "") or "").strip()
    if not (city and state and zip_code) and line2:
        pc, ps, pz = _parse_city_state_zip(line2)
        city = city or pc
        state = state or ps
        zip_code = zip_code or pz
    if not (line1 and city and state and zip_code):
        return None, "missing_address"
    return {
        "name": (bill.get("payer_name") or meta.get("customer_name") or "Utility Customer").strip()[:40],
        "address_line1": line1,
        "address_city": city,
        "address_state": state,
        "address_zip": zip_code,
        "address_country": "US",
    }, ""


def _load_print_mail_runtime(conn: Conn) -> tuple[bool, str, str, dict]:
    row = saved_providers(conn, "print_mail").get("print_mail")
    if not row:
        return False, "lob", "", {}
    cfg = decrypt_config_secrets(row["config"] if isinstance(row["config"], dict) else {}, ("webhook_secret",))
    return bool(row["enabled"]), (cfg.get("vendor") or "lob").strip(), decrypt_secret((row["api_key"] or "").strip()), cfg


def _mailmanapi_request(
    api_url: str, api_key: str, to_addr: dict, from_addr: dict, pdf_bytes: bytes, reference_number: str, color: bool
) -> urllib.request.Request:
    """A First-Class letter for https://mailmanapi.com, which prints the addresses on a page of their own."""

    def address(a: dict) -> dict:
        return {
            "name": a["name"],
            "line1": a["address_line1"],
            "city": a["address_city"],
            "state": a["address_state"],
            "zip": a["address_zip"],
        }

    letter = {
        "product": "letter",
        "service": "first_class",
        "send": True,
        "reference": reference_number,
        "to": address(to_addr),
        "from": address(from_addr),
        "document": {"pdf_base64": base64.b64encode(pdf_bytes).decode("ascii")},
        "options": {"color": color},
    }
    return urllib.request.Request(
        api_url,
        data=json.dumps(letter).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            # A statement tried again after a lost answer gets the letter it already has, not a second one.
            "Idempotency-Key": f"statement-{reference_number}",
        },
        method="POST",
    )


def _send_letter_to_print_mail_api(
    vendor: str,
    api_key: str,
    cfg: dict,
    to_addr: dict,
    pdf_bytes: bytes,
    description: str,
    reference_number: str,
) -> str:
    """Dispatch a single-page PDF letter to the configured print-and-mail vendor API."""
    if is_demo_mode():
        return f"demo_ltr_{uuid.uuid4().hex[:10]}"

    api_url = (cfg.get("api_url") or "https://api.lob.com/v1/letters").strip()
    from_addr = {
        "name": (cfg.get("from_name") or "Municipal Utility Billing").strip()[:40],
        "address_line1": (cfg.get("from_address_line1") or "").strip(),
        "address_city": (cfg.get("from_city") or "").strip(),
        "address_state": (cfg.get("from_state") or "").strip(),
        "address_zip": (cfg.get("from_zip") or "").strip(),
        "address_country": "US",
    }

    if vendor == "mailmanapi":
        req = _mailmanapi_request(
            api_url, api_key, to_addr, from_addr, pdf_bytes, reference_number, bool(cfg.get("color", False))
        )
    elif vendor == "custom_webhook":
        payload = json.dumps({
            "reference_number": reference_number,
            "description": description,
            "to": to_addr,
            "from": from_addr,
            "address_placement": cfg.get("address_placement") or "insert_blank_page",
            "color": bool(cfg.get("color", False)),
            "pdf_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        }).encode("utf-8")
        req = urllib.request.Request(
            api_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
    else:
        # Lob / PostGrid compatible multipart/form-data upload
        boundary = f"----DocketHallMail{uuid.uuid4().hex}"
        parts: list[bytes] = []

        def _add_field(name: str, value: str) -> None:
            parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n".encode()
            )

        _add_field("description", description[:255])
        _add_field("color", "true" if cfg.get("color") else "false")
        _add_field("address_placement", cfg.get("address_placement") or "insert_blank_page")
        _add_field("metadata[reference_number]", reference_number)
        for k, v in to_addr.items():
            _add_field(f"to[{k}]", str(v))
        for k, v in from_addr.items():
            _add_field(f"from[{k}]", str(v))
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{reference_number}.pdf"\r\n'
            f"Content-Type: application/pdf\r\n\r\n".encode()
            + pdf_bytes
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        body_bytes = b"".join(parts)
        auth_b64 = base64.b64encode(f"{api_key}:".encode()).decode("ascii")
        req = urllib.request.Request(
            api_url,
            data=body_bytes,
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Authorization": f"Basic {auth_b64}",
            },
            method="POST",
        )

    try:
        with http_client.public_urlopen(http_client.PRINT_MAIL, req) as resp:
            raw_bytes = resp.read(_MAX_PRINT_MAIL_RESP_BYTES + 1)
            if len(raw_bytes) > _MAX_PRINT_MAIL_RESP_BYTES:
                raise RuntimeError("Mail API response too large")
            raw_resp = raw_bytes.decode("utf-8", errors="replace")
            data = json.loads(raw_resp) if raw_resp else {}
            return str(data.get("id") or data.get("job_id") or f"mail_{uuid.uuid4().hex[:10]}")
    except urllib.error.HTTPError as exc:
        err_body = exc.read(_MAX_PRINT_MAIL_ERR_BYTES).decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"Mail API HTTP {exc.code}: {err_body}") from exc


@router.get("/batches/{batch_id}/mail-preview")
def preview_utility_batch_mail(batch_id: str, _: dict = Depends(require_utilities_staff)):
    with pool.connection() as conn:
        enabled, vendor, api_key, _ = _load_print_mail_runtime(conn)
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM municipal_bills "
                "WHERE bill_type = 'utility' AND statement_meta->>'batch_id' = %s "
                "ORDER BY id ASC"
            ).format(sql.SQL(_BILL_COLS)),
            (batch_id.strip(),),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="No utility statements found for this batch")
        bills = [row_to_bill(r, include_private=True) for r in rows]
        mailable = 0
        skipped_paperless = 0
        skipped_missing = 0
        skipped_mailed = 0
        for b in bills:
            to_addr, reason = _resolve_bill_mailing_address(conn, b)
            if to_addr:
                mailable += 1
            elif reason == "paperless":
                skipped_paperless += 1
            elif reason == "already_mailed":
                skipped_mailed += 1
            else:
                skipped_missing += 1
    return {
        "batch_id": batch_id.strip(),
        "configured": bool(enabled and api_key),
        "vendor": vendor,
        "total_bills": len(bills),
        "mailable_count": mailable,
        "skipped_paperless": skipped_paperless,
        "skipped_missing_address": skipped_missing,
        "skipped_already_mailed": skipped_mailed,
    }


@router.post("/batches/{batch_id}/mail")
def mail_utility_batch(
    batch_id: str,
    *,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    user: dict = Depends(require_utilities_staff),
):
    require_not_demo_mode("Mailing utility statements")
    with pool.connection() as conn:
        enabled, vendor, api_key, cfg = _load_print_mail_runtime(conn)
        if not enabled or not api_key:
            raise HTTPException(
                status_code=400,
                detail="Print & Mail integration is not enabled. Configure it under Admin -> Integrations.",
            )
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM municipal_bills "
                "WHERE bill_type = 'utility' AND statement_meta->>'batch_id' = %s "
                "ORDER BY id ASC"
            ).format(sql.SQL(_BILL_COLS)),
            (batch_id.strip(),),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="No utility statements found for this batch")
        bills = [row_to_bill(r, include_private=True) for r in rows]
        other_format = other_format_html(conn)
        pay_page = online_pay_base(conn)
        resolved_addrs: list[tuple[dict, dict | None]] = []
        for b in bills:
            to_addr, _reason = _resolve_bill_mailing_address(conn, b)
            resolved_addrs.append((b, to_addr))

    sent_count = 0
    skipped_count = 0
    failed_count = 0
    remaining_count = 0
    errors: list[dict] = []

    for b, to_addr in resolved_addrs:
        if not to_addr:
            skipped_count += 1
            continue
        if sent_count + failed_count >= limit:
            remaining_count += 1
            continue
        with pool.connection() as conn, conn.transaction():
            claimed = claim_for_mailing(conn, b["id"], vendor)
        if not claimed:
            skipped_count += 1
            continue
        try:
            pdf_bytes = render_utility_statement_pdf(b, other_format, pay_page)
            job_id = _send_letter_to_print_mail_api(
                vendor,
                api_key,
                cfg,
                to_addr,
                pdf_bytes,
                f"Utility Statement {b['reference_number']}",
                b["reference_number"],
            )
            with pool.connection() as conn, conn.transaction():
                mark_mailed(conn, b["id"], vendor, job_id)
            sent_count += 1
        except Exception:
            logger.warning("Print & Mail dispatch failed for bill %s", b["reference_number"], exc_info=True)
            failed_count += 1
            with pool.connection() as conn, conn.transaction():
                mark_mailing_failed(conn, b["id"], vendor)
            errors.append({"reference_number": b["reference_number"], "error": "Print & Mail dispatch failed; check server logs"})

    record_audit(
        user["username"],
        "utilities.mail_batch",
        "utility_batch",
        batch_id.strip(),
        f"Mailed {sent_count} statements via {vendor} (skipped={skipped_count}, failed={failed_count})",
    )
    return {
        "batch_id": batch_id.strip(),
        "vendor": vendor,
        "sent_count": sent_count,
        "skipped_count": skipped_count,
        "failed_count": failed_count,
        "remaining_count": remaining_count,
        "errors": errors,
    }


MAX_MAIL_WEBHOOK_BYTES = 1024 * 1024  # 1 MiB


class MailWebhookOut(PublicAnswer):
    """``ignored`` answers an event with no job, or one that says nothing about where the letter is."""

    ok: bool
    ignored: bool | None = None
    updated: bool | None = None
    mail_status: str | None = None


async def _read_webhook_body(request: Request) -> bytes:
    """The body of a webhook call, refused when it is too large."""
    content_len = request.headers.get("content-length")
    if content_len:
        try:
            if int(content_len) > MAX_MAIL_WEBHOOK_BYTES:
                raise HTTPException(status_code=413, detail="Webhook payload too large")
        except ValueError:
            pass

    chunks: list[bytes] = []
    total_bytes = 0
    async for chunk in request.stream():
        total_bytes += len(chunk)
        if total_bytes > MAX_MAIL_WEBHOOK_BYTES:
            raise HTTPException(status_code=413, detail="Webhook payload too large")
        chunks.append(chunk)
    return b"".join(chunks)


def _signature_parts(sig_hdr: str, ts: str) -> tuple[str, list[str]]:
    """The time and the v1 signatures of a signature header, which may be a bare signature."""
    v1_sigs: list[str] = []
    has_kv = False
    for item in sig_hdr.split(","):
        if "=" in item:
            has_kv = True
            k, v = item.split("=", 1)
            k = k.strip()
            v = v.strip()
            if k == "t" and not ts:
                ts = v
            elif k == "v1" and v:
                v1_sigs.append(v)
    if not has_kv and sig_hdr:
        v1_sigs.append(sig_hdr)
    return ts, v1_sigs


def _standard_signature_matches(secret: str, headers: Mapping[str, str], raw_body: bytes) -> bool:
    """The same for a service that signs as https://www.standardwebhooks.com says, such as MailmanAPI."""
    ts = (headers.get("webhook-timestamp") or "").strip()
    try:
        if abs(time.time() - int(ts)) > 300:  # harmless: a second more or less makes no difference
            return False
        key = base64.b64decode(secret.removeprefix("whsec_"), validate=True)
    except ValueError:
        return False
    signed_payload = f"{headers.get('webhook-id') or ''}.{ts}.".encode() + raw_body
    expected = "v1," + base64.b64encode(hmac.new(key, signed_payload, hashlib.sha256).digest()).decode("ascii")
    return any(constant_time_equal(given, expected) for given in headers["webhook-signature"].split())


def _signature_matches(secret: str, headers: Mapping[str, str], raw_body: bytes) -> bool:
    """Whether the body carries a recent signature made with the secret."""
    if headers.get("webhook-signature"):
        return _standard_signature_matches(secret, headers, raw_body)
    sig_hdr = (headers.get("Lob-Signature") or "").strip() or (headers.get("X-Webhook-Signature") or "").strip()
    if not sig_hdr:
        return False
    ts_hdr = (
        (headers.get("Lob-Signature-Timestamp") or "").strip()
        or (headers.get("X-Webhook-Timestamp") or "").strip()
    )
    ts, v1_sigs = _signature_parts(sig_hdr, ts_hdr)
    if not (ts and v1_sigs):
        return False
    try:
        if abs(time.time() - int(ts)) > 300:
            return False
        signed_payload = f"{ts}.".encode() + raw_body
        expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
        return any(constant_time_equal(v1, expected) for v1 in v1_sigs)
    except ValueError:
        return False


def _require_verified_webhook(headers: Mapping[str, str], raw_body: bytes) -> None:
    with pool.connection() as conn:
        enabled, vendor, _, cfg = _load_print_mail_runtime(conn)
    if not enabled:
        raise HTTPException(status_code=403, detail="Print & Mail integration is disabled")
    tenant_secret = (cfg.get("webhook_secret") or "").strip()
    secret = tenant_secret if is_multi_tenant() else tenant_secret or read_env_or_file("PRINT_MAIL_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    provided_secret = (headers.get("X-Webhook-Secret") or "").strip()
    verified = _signature_matches(secret, headers, raw_body)
    if (
        not verified
        and vendor == "custom_webhook"
        and bool(cfg.get("allow_static_webhook_secret", False))
        and provided_secret
        and constant_time_equal(provided_secret, secret)
    ):
        verified = True
    if not verified:
        raise HTTPException(status_code=401, detail="Invalid webhook signature")


def _mail_event(raw_body: bytes) -> tuple[str, str]:
    """The job a webhook call is about, and what happened to it."""
    try:
        payload = json.loads(raw_body)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid webhook payload")

    nested = payload.get("body") or payload.get("data")
    body_obj = nested if isinstance(nested, dict) else payload
    job_id = str(body_obj.get("id") or payload.get("job_id") or "").strip()
    ev_type = str(
        (payload.get("event_type") or {}).get("id")
        if isinstance(payload.get("event_type"), dict)
        else payload.get("status") or payload.get("event_type") or payload.get("type") or ""
    ).strip().lower()
    return job_id, ev_type


# What an event says about the letter, by its name without "letter.", "certified." and "mail.". These are Lob's event
# types (https://github.com/lob/lob-openapi), MailmanAPI's (https://mailmanapi.com/developers#webhooks) and the plain
# words another service may send. Any other event says nothing about where the letter is, so the statement keeps the
# status it has: that includes a proof being rendered, a view, and everything about the return envelope, which is not
# the statement.
_MAIL_STATUSES = {
    "mailed": "mailed",
    "in_transit": "in_transit",
    "in_local_area": "in_transit",
    "processed_for_delivery": "in_transit",
    "re-routed": "in_transit",
    "international_exit": "in_transit",
    "pickup_available": "in_transit",
    "delivered": "delivered",
    "returned": "returned",
    "returned_to_sender": "returned",
    "failed": "failed",
    "rejected": "failed",
    "deleted": "canceled",
    "canceled": "canceled",
    "cancelled": "canceled",
}


def _mail_status(ev_type: str) -> str | None:
    return _MAIL_STATUSES.get(ev_type.removeprefix("letter.").removeprefix("certified.").removeprefix("mail."))


def _process_webhook(headers: Mapping[str, str], raw_body: bytes) -> dict:
    _require_verified_webhook(headers, raw_body)
    job_id, ev_type = _mail_event(raw_body)
    new_status = _mail_status(ev_type)
    if not job_id or not new_status:
        return {"ok": True, "ignored": True}

    with pool.connection() as conn:
        updated = record_mail_progress(conn, job_id, new_status)
    return {"ok": True, "updated": updated, "mail_status": new_status}


@router.post("/mail-webhook", response_model=MailWebhookOut, response_model_exclude_unset=True)
async def print_mail_webhook(request: Request):
    """Receive delivery/tracking updates from print-and-mail vendors (e.g., Lob, MailmanAPI)."""
    raw_body = await _read_webhook_body(request)
    return await run_in_threadpool(_process_webhook, request.headers, raw_body)
