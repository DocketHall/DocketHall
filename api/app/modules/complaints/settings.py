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

"""Saving the settings of the complaints screens. ``load_complaint_settings`` in ``schema`` reads them."""
from __future__ import annotations

from ...audit import record_audit
from ...db import pool
from . import queries
from .models import ComplaintSettingsIn
from .schema import DEFAULT_HEARING_BODY, DEFAULT_ORDINANCE_PRESETS, load_complaint_settings


def save_settings(body: ComplaintSettingsIn, actor: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        # Settings left out of the request keep their saved value.
        merged = {**load_complaint_settings(conn), **body.model_dump(include=body.model_fields_set)}
        presets = [str(p).strip() for p in merged["ordinance_presets"] if str(p).strip()]
        queries.save_settings(
            conn,
            code_citation=merged["code_citation"].strip(),
            privacy_statute=merged["privacy_statute"].strip(),
            max_compliance_days=max(0, min(3650, int(merged["max_compliance_days"]))),
            hearing_body=merged["hearing_body"].strip() or DEFAULT_HEARING_BODY,
            hearing_request_days=merged["hearing_request_days"],
            hearing_instructions=merged["hearing_instructions"].strip(),
            presets=presets or list(DEFAULT_ORDINANCE_PRESETS),
            shown=lambda _: load_complaint_settings(conn),
        )
        result = load_complaint_settings(conn)
        record_audit(actor, "complaints.settings.update", "complaint_settings", "1", "Updated complaint settings", conn=conn)
        return result
