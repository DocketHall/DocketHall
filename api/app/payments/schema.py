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

"""Configurable Native Online Payments via Stripe Checkout REST API."""
import base64
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from fastapi import HTTPException

from ..crypto import decrypt_secret
from ..db import pool
from ..integrations import _mask_key

logger = logging.getLogger(__name__)
_MAX_STRIPE_RESP_BYTES = 2 * 1024 * 1024
_MAX_STRIPE_ERR_BYTES = 65536
_DOLLAR_AMOUNT_RE = re.compile(r"\$\s*([0-9]+(?:\.[0-9]{1,2})?)(?![0-9]|\.[0-9])")
_LEADING_AMOUNT_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]{1,2})?)(?![0-9]|\.[0-9])")
_PURE_AMOUNT_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]{1,2})?)\s*$")
_NEG_AMOUNT_RE = re.compile(r"(?:^\s*-\s*\$?\s*[0-9]|-\s*\$\s*[0-9])")

SCHEMA = """
CREATE TABLE IF NOT EXISTS municipal_bills (
    id               BIGSERIAL PRIMARY KEY,
    reference_number TEXT NOT NULL UNIQUE,
    bill_type        TEXT NOT NULL DEFAULT 'utility',
    account_number   TEXT NOT NULL DEFAULT '',
    payer_name       TEXT NOT NULL DEFAULT '',
    payer_email      TEXT NOT NULL DEFAULT '',
    service_address  TEXT NOT NULL DEFAULT '',
    description      TEXT NOT NULL DEFAULT '',
    amount_due       TEXT NOT NULL DEFAULT '',
    due_date         TEXT NOT NULL DEFAULT '',
    payment_status   TEXT NOT NULL DEFAULT 'unpaid',
    paid_at          TIMESTAMPTZ,
    payment_method   TEXT NOT NULL DEFAULT '',
    payment_ref      TEXT NOT NULL DEFAULT '',
    notes            TEXT NOT NULL DEFAULT '',
    created_by       TEXT NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    line_items       JSONB NOT NULL DEFAULT '[]'::jsonb,
    amount_paid      TEXT NOT NULL DEFAULT '',
    late_fee_applied BOOLEAN NOT NULL DEFAULT FALSE,
    dispute_status   TEXT NOT NULL DEFAULT '',
    dispute_notes    TEXT NOT NULL DEFAULT '',
    gl_account_code  TEXT NOT NULL DEFAULT '',
    statement_meta   JSONB NOT NULL DEFAULT '{}'::jsonb,
    mail_provider    TEXT NOT NULL DEFAULT '',
    mail_job_id      TEXT NOT NULL DEFAULT '',
    mail_status      TEXT NOT NULL DEFAULT '',
    mailed_at        TIMESTAMPTZ
);
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS line_items JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS amount_paid TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS late_fee_applied BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS dispute_status TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS dispute_notes TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS gl_account_code TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS statement_meta JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS mail_provider TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS mail_job_id TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS mail_status TEXT NOT NULL DEFAULT '';
ALTER TABLE municipal_bills ADD COLUMN IF NOT EXISTS mailed_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS municipal_bills_ref_idx ON municipal_bills(reference_number);
CREATE INDEX IF NOT EXISTS municipal_bills_acct_idx ON municipal_bills(account_number);
CREATE INDEX IF NOT EXISTS municipal_bills_email_idx ON municipal_bills(LOWER(payer_email));

CREATE TABLE IF NOT EXISTS bill_transactions (
    id              BIGSERIAL PRIMARY KEY,
    bill_id         BIGINT NOT NULL REFERENCES municipal_bills(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL DEFAULT 'payment',
    amount_cents    INTEGER NOT NULL DEFAULT 0,
    payment_method  TEXT NOT NULL DEFAULT '',
    payment_ref     TEXT NOT NULL DEFAULT '',
    reason          TEXT NOT NULL DEFAULT '',
    recorded_by     TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS bill_transactions_bill_idx ON bill_transactions(bill_id, id);

CREATE TABLE IF NOT EXISTS billing_automation_settings (
    id                      INTEGER PRIMARY KEY DEFAULT 1,
    auto_late_fees_enabled  BOOLEAN NOT NULL DEFAULT FALSE,
    grace_days              INTEGER NOT NULL DEFAULT 5,
    flat_fee                TEXT NOT NULL DEFAULT '$15.00',
    percent_fee             DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    delinquency_notice_days INTEGER NOT NULL DEFAULT 15,
    send_emails             BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO billing_automation_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS stripe_processed_sessions (
    session_id   TEXT PRIMARY KEY,
    item_type    TEXT NOT NULL DEFAULT '',
    item_id      BIGINT NOT NULL DEFAULT 0,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS unapplied_payments (
    id               BIGSERIAL PRIMARY KEY,
    session_id       TEXT NOT NULL UNIQUE,
    item_type        TEXT NOT NULL DEFAULT '',
    item_id          BIGINT NOT NULL DEFAULT 0,
    bill_type        TEXT NOT NULL DEFAULT '',
    reference_number TEXT NOT NULL DEFAULT '',
    amount_cents     INTEGER NOT NULL DEFAULT 0,
    currency         TEXT NOT NULL DEFAULT '',
    reason           TEXT NOT NULL DEFAULT '',
    status           TEXT NOT NULL DEFAULT 'open',
    resolution       TEXT NOT NULL DEFAULT '',
    resolution_note  TEXT NOT NULL DEFAULT '',
    resolved_by      TEXT NOT NULL DEFAULT '',
    resolved_at      TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

_US_DATE_RE = re.compile(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})$")


def _statement_mailing_zip(meta: dict) -> str:
    """Text ending in the statement's mailing ZIP. For matching only: never return it to the public."""
    return str(meta.get("mailing_zip") or meta.get("mailing_address_line2") or "")


def normalize_date(raw: str | None) -> str:
    """Return a typed calendar date as YYYY-MM-DD. Accepts YYYY-MM-DD and US M/D/YYYY; raises ValueError."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    m = _US_DATE_RE.match(cleaned)
    if m:
        year = int(m.group(3))
        parsed = date(year + 2000 if year < 100 else year, int(m.group(1)), int(m.group(2)))
    elif re.match(r"^\d{4}-\d{2}-\d{2}$", cleaned):
        parsed = date.fromisoformat(cleaned)
    else:
        raise ValueError("expected YYYY-MM-DD or MM/DD/YYYY")
    if parsed.year < 1900:
        raise ValueError("year is out of range")
    return parsed.isoformat()


def _backfill_due_dates(conn) -> None:
    """Rewrite due dates stored as typed (MM/DD/YYYY): late fees only match YYYY-MM-DD."""
    rows = conn.execute(
        "SELECT id, due_date FROM municipal_bills "
        "WHERE due_date ~ '^[[:space:]]*[0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{2,4}[[:space:]]*$' FOR UPDATE"
    ).fetchall()
    for bill_id, raw in rows:
        try:
            clean = normalize_date(raw)
        except ValueError:
            logger.warning("Bill #%s has an unreadable due date and will not receive late fees", bill_id)
            continue
        conn.execute("UPDATE municipal_bills SET due_date = %s WHERE id = %s", (clean, bill_id))


def bootstrap() -> None:
    with pool.connection() as conn:
        from ..locks import AdvisoryLock
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.PAYMENTS_SCHEMA,))
        conn.execute(SCHEMA)
        _backfill_due_dates(conn)


def _parse_cents(fee_text: str) -> int:
    """Parse a currency string (including `+`-delimited composite fees like
    `"$50.00 + $100.00 deposit"`) into integer cents using exact Decimal math,
    without summing unrelated prose numbers (`"$50.00 for 4 hours"`, `"ages 6-12"`).
    """
    cleaned = str(fee_text or "").replace(",", "").strip()
    if not cleaned:
        return 0
    total = 0
    for idx, seg in enumerate(cleaned.split("+")):
        s = seg.strip()
        if not s:
            continue
        if _NEG_AMOUNT_RE.search(s):
            return 0
        m = _DOLLAR_AMOUNT_RE.search(s)
        if m is None:
            m = _LEADING_AMOUNT_RE.match(s) if idx == 0 else _PURE_AMOUNT_RE.match(s)
        if m is None:
            continue
        try:
            cents = int((Decimal(m.group(1)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        except (InvalidOperation, ValueError):
            continue
        if cents < 0:
            return 0
        total += cents
    return total


def _get_external_payment_url(conn) -> str:
    row = conn.execute(
        "SELECT config FROM core_integrations WHERE provider = 'stripe'"
    ).fetchone()
    if row and isinstance(row[0], dict):
        ext = str(row[0].get("external_payment_url") or "").strip()
        if ext:
            return ext
    if conn.execute("SELECT to_regclass('permit_portal_settings')").fetchone()[0]:
        prow = conn.execute(
            "SELECT payment_url FROM permit_portal_settings WHERE id = 1"
        ).fetchone()
        if prow and str(prow[0] or "").strip():
            return str(prow[0]).strip()
    return ""


def _load_stripe_row(conn) -> dict:
    ext_url = _get_external_payment_url(conn)
    row = conn.execute(
        "SELECT enabled, api_key, project_id, config, validated_at, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'stripe'"
    ).fetchone()
    if not row:
        return {
            "provider": "stripe",
            "enabled": False,
            "has_secret_key": False,
            "secret_key_masked": "",
            "publishable_key": "",
            "has_webhook_secret": False,
            "webhook_secret_masked": "",
            "currency": "usd",
            "external_payment_url": ext_url,
            "validated_at": None,
            "last_status": "",
            "updated_by": "",
            "updated_at": None,
        }
    cfg = dict(row[3]) if isinstance(row[3], dict) else {}
    sk = decrypt_secret((row[1] or "").strip())
    wh = decrypt_secret((cfg.get("webhook_secret") or "").strip())
    return {
        "provider": "stripe",
        "enabled": bool(row[0]),
        "has_secret_key": bool(sk),
        "secret_key_masked": _mask_key(sk),
        "publishable_key": (row[2] or "").strip(),
        "has_webhook_secret": bool(wh),
        "webhook_secret_masked": _mask_key(wh),
        "currency": (cfg.get("currency") or "usd").lower(),
        "external_payment_url": ext_url,
        "validated_at": row[4].isoformat() if row[4] else None,
        "last_status": row[5] or "",
        "updated_by": row[6] or "",
        "updated_at": row[7].isoformat() if row[7] else None,
    }


def _get_active_stripe_secrets() -> tuple[str, str, str] | None:
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'stripe'"
        ).fetchone()
    if not row or not row[0]:
        return None
    sk = decrypt_secret((row[1] or "").strip())
    if not sk:
        return None
    cfg = dict(row[2]) if isinstance(row[2], dict) else {}
    return sk, decrypt_secret((cfg.get("webhook_secret") or "").strip()), (cfg.get("currency") or "usd").lower()


def _stripe_request(
    method: str, path: str, secret_key: str, form_data: dict | None = None, idempotency_key: str = ""
) -> dict:
    url = f"https://api.stripe.com{path}"
    auth_b64 = base64.b64encode(f"{secret_key}:".encode("utf-8")).decode("ascii")
    headers = {
        "Authorization": f"Basic {auth_b64}",
        "User-Agent": "DocketHall-Payments",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    data = None
    if form_data is not None:
        data = urllib.parse.urlencode(form_data).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            body_bytes = resp.read(_MAX_STRIPE_RESP_BYTES + 1)
            if len(body_bytes) > _MAX_STRIPE_RESP_BYTES:
                raise ValueError("Stripe API response exceeded size limit")
            return json.loads(body_bytes.decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read(_MAX_STRIPE_ERR_BYTES).decode("utf-8", errors="replace")
        try:
            err_msg = (json.loads(raw).get("error") or {}).get("message") or raw
        except Exception:
            err_msg = raw
        logger.warning("Stripe API HTTP %s: %s", e.code, str(err_msg)[:240])
        raise HTTPException(status_code=400, detail="Payment provider rejected the request")
    except Exception:
        logger.warning("Stripe API request failed", exc_info=True)
        raise HTTPException(status_code=502, detail="Could not reach Stripe")


