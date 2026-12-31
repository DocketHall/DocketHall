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

"""Which permits an applicant may still add documents to."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from tests.support.pdf_files import small_pdf



class _FakeConnBase:
    """Minimal context-manager connection stub supporting conn.transaction()."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def transaction(self):
        return self


class ApplicantUploadTests(unittest.TestCase):
    def test_applicant_blocked_on_terminal_permits_and_approved_as_built_not_reset(self):
        from app.modules.permits.documents import documents as pdocs
        from fastapi import HTTPException

        applicant = {"id": 7, "username": "alice", "role": "applicant", "permissions": ["permits.submit"]}
        base_permit = {
            "id": 10,
            "permit_number": "PRM-2026-0010",
            "applicant_user_id": 7,
            "property_address": "100 Main St",
            "parcel_id": "P-1",
            "owner_name": "Alice",
            "status": "denied",
            "requires_as_built": True,
            "as_built_status": "approved",
            "as_built_approver_role": "city_engineer",
        }

        class _NoOpConn(_FakeConnBase):
            def __init__(self):
                self.queries: list[str] = []

            def execute(self, q, params=()):
                self.queries.append(str(q))
                res = MagicMock()
                res.fetchone.return_value = None
                res.fetchall.return_value = []
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _NoOpConn()

        for terminal_status in ("denied", "withdrawn", "expired", "closed"):
            p = dict(base_permit, status=terminal_status)
            fake_file = MagicMock()
            fake_file.filename = "plan.pdf"
            fake_file.read = AsyncMock(return_value=small_pdf("test"))
            with (
                patch.object(pdocs, "require_not_demo_mode"),
                patch.object(pdocs, "pool", fake_pool),
                patch.object(pdocs, "get_permit_or_404", return_value=p),
            ):
                with self.assertRaises(HTTPException) as ctx:
                    asyncio.run(
                        pdocs.upload_permit_document(
                            permit_id=10,
                            request=MagicMock(),
                            file=fake_file,
                            doc_category="Plans",
                            title="Plan",
                            inspection_id=None,
                            revision_round=1,
                            user=applicant,
                        )
                    )
                self.assertEqual(ctx.exception.status_code, 400, f"Status {terminal_status!r} must be rejected")

        # Uploading an As-Built doc on an issued permit with as_built_status='approved' must NOT reset status
        approved_permit = dict(base_permit, status="issued", as_built_status="approved")
        conn_approved = _NoOpConn()
        fake_pool.connection.return_value = conn_approved
        fake_file = MagicMock()
        fake_file.filename = "asbuilt.pdf"
        fake_file.read = AsyncMock(return_value=small_pdf("asbuilt"))
        email_mock = MagicMock()

        with (
            patch.object(pdocs, "require_not_demo_mode"),
            patch.object(pdocs, "pool", fake_pool),
            patch.object(pdocs, "get_permit_or_404", return_value=approved_permit),
            patch.object(pdocs, "validate_document_upload", return_value="application/pdf"),
            patch.object(pdocs, "document_storage", return_value=MagicMock()),
            patch.object(pdocs, "document_bucket", return_value="b"),
            patch.object(pdocs, "find_or_create_parcel_for_permit", return_value=None),
            patch.object(pdocs, "notify_permit_staff"),
            patch.object(pdocs, "send_direct_email", email_mock),
        ):
            asyncio.run(
                pdocs.upload_permit_document(
                    permit_id=10,
                    request=MagicMock(),
                    file=fake_file,
                    doc_category="As-Built",
                    title="As-Built",
                    inspection_id=None,
                    revision_round=1,
                    user=applicant,
                )
            )
        self.assertFalse(any("as_built_status = 'under_review'" in q for q in conn_approved.queries))
        email_mock.assert_not_called()

        # Uploading an As-Built doc when as_built_status='pending_submission' DOES transition to under_review
        pending_permit = dict(base_permit, status="issued", as_built_status="pending_submission")
        conn_pending = _NoOpConn()
        fake_pool.connection.return_value = conn_pending
        fake_file2 = MagicMock()
        fake_file2.filename = "asbuilt2.pdf"
        fake_file2.read = AsyncMock(return_value=small_pdf("asbuilt2"))
        with (
            patch.object(pdocs, "require_not_demo_mode"),
            patch.object(pdocs, "pool", fake_pool),
            patch.object(pdocs, "get_permit_or_404", return_value=pending_permit),
            patch.object(pdocs, "validate_document_upload", return_value="application/pdf"),
            patch.object(pdocs, "document_storage", return_value=MagicMock()),
            patch.object(pdocs, "document_bucket", return_value="b"),
            patch.object(pdocs, "find_or_create_parcel_for_permit", return_value=None),
            patch.object(pdocs, "notify_permit_staff"),
            patch.object(pdocs, "send_direct_email"),
        ):
            asyncio.run(
                pdocs.upload_permit_document(
                    permit_id=10,
                    request=MagicMock(),
                    file=fake_file2,
                    doc_category="As-Built",
                    title="As-Built",
                    inspection_id=None,
                    revision_round=1,
                    user=applicant,
                )
            )
        self.assertTrue(any("as_built_status = 'under_review'" in q for q in conn_pending.queries))
