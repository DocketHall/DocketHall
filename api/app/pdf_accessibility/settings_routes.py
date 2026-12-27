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

"""The routes for the publishing policy, the compliance date and the accessibility contact."""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql
from pydantic import BaseModel, Field

from ..bounded_types import Email, ListedPhone
from ..rows import Conn
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..db import pool
from ..pdf.access import require_pdf_tools
from .companions import VALID_POLICIES, get_pdf_settings_row
from .status import _CONTACT_KEYS, get_accessibility_contact, setup_warnings

router = APIRouter(prefix="/api/pdf", tags=["pdf"])


class PdfAccessibilitySettingsIn(BaseModel):
    publish_policy: str = Field("strict", max_length=32)
    remediation_sla_days: int = Field(5, ge=1, le=30)
    # Left out (None) keeps the stored value
    compliance_date: str | None = Field(None, max_length=10)
    contact_name: str | None = Field(None, max_length=160)
    contact_title: str | None = Field(None, max_length=160)
    contact_phone: ListedPhone | None = None
    contact_email: Email | None = None
    remediation_target: str | None = Field(None, max_length=200)


def _settings_view(conn: Conn) -> dict[str, Any]:
    return {**get_pdf_settings_row(conn), **get_accessibility_contact(conn), "warnings": setup_warnings(conn)}


@router.get("/settings")
def get_pdf_accessibility_settings(
    _: dict = Depends(require_pdf_tools),
):
    with pool.connection() as conn:
        return _settings_view(conn)


@router.put("/settings")
def update_pdf_accessibility_settings(
    body: PdfAccessibilitySettingsIn,
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Updating PDF accessibility settings")
    policy = (body.publish_policy or "strict").strip().lower()
    if policy not in VALID_POLICIES:
        raise HTTPException(status_code=400, detail="publish_policy must be 'advisory' or 'strict'")
    sla_days = max(1, min(30, int(body.remediation_sla_days)))
    changes: dict[str, Any] = {
        key: value.strip() for key in _CONTACT_KEYS if (value := getattr(body, key)) is not None
    }
    if body.compliance_date is not None:
        try:
            changes["compliance_date"] = date.fromisoformat(body.compliance_date.strip())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="compliance_date must be a date (YYYY-MM-DD)") from exc
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO pdf_accessibility_settings (id, publish_policy, remediation_sla_days, updated_by, updated_at) "
            "VALUES (1, %s, %s, %s, now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "  publish_policy = EXCLUDED.publish_policy, "
            "  remediation_sla_days = EXCLUDED.remediation_sla_days, "
            "  updated_by = EXCLUDED.updated_by, "
            "  updated_at = now()",
            (policy, sla_days, user["username"]),
        )
        for key, value in changes.items():
            conn.execute(
                sql.SQL("UPDATE pdf_accessibility_settings SET {} = %s WHERE id = 1").format(sql.Identifier(key)),
                (value,),
            )
        out = _settings_view(conn)
    record_audit(
        user["username"],
        "pdf.settings_update",
        "settings",
        "pdf_accessibility",
        f"Set PDF publish policy to {policy}, SLA {sla_days} day(s)",
    )
    return out
