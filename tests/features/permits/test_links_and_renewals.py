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

"""Links and renewals."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from unittest.mock import MagicMock, patch

from tests.support.paths import REPO

REPO_ROOT = REPO

def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

API_ROOT = REPO_ROOT / "api"

class _FakeConnBase:
    """Minimal context-manager connection stub supporting conn.transaction()."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def transaction(self):
        return self


class LinksAndRenewalsTests(unittest.TestCase):
    def test_permit_link_post_is_rate_limited(self):
        rl = _load_module("rate_limit_r118", "api/app/rate_limit.py")
        rule = rl.match_rate_limit_rule("POST", "/api/permits/42/links")
        self.assertIsNotNone(rule)
        self.assertEqual(rule[0], "/api/permits/links")
        self.assertGreater(rule[1], 0)
        self.assertGreater(rule[2], 0)

    def test_renew_permit_rejects_non_renewable_statuses_and_inactive_catalog(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.permits import workflow_and_inspections as wf
        from fastapi import HTTPException

        base_src = {
            "id": 10,
            "permit_number": "PRM-2026-0010",
            "applicant_user_id": 7,
            "applicant_username": "alice",
            "permit_type_id": 1,
            "permit_use_id": 2,
            "permit_type_name": "Building",
            "permit_use_name": "Deck",
            "applicant_name": "Alice Smith",
            "applicant_email": "alice@example.com",
            "applicant_phone": "555-0100",
            "property_address": "123 Main St",
            "building_name": "",
            "suite_name": "",
            "parcel_id": "P-1",
            "owner_name": "Alice Smith",
            "contractor_id": None,
            "contractor_name": "",
            "contractor_license": "",
            "project_description": "Deck",
            "estimated_value": "5000",
            "project_name": "",
            "custom_data": {},
            "accepted_terms": True,
            "fee_amount": "$50.00",
            "permit_kind": "construction",
            "status": "draft",
        }
        user = {"id": 7, "username": "alice", "role": "applicant", "permissions": ["permits.submit"]}

        class _NoOpConn(_FakeConnBase):
            def execute(self, *args, **kwargs):
                res = MagicMock()
                res.fetchone.return_value = None
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _NoOpConn()

        for bad_status in ("draft", "denied", "submitted", "under_review", "needs_info", "withdrawn"):
            src = dict(base_src, status=bad_status)
            with (
                patch.object(wf, "pool", fake_pool),
                patch.object(wf, "_get_permit_or_404", return_value=src),
                patch.object(wf, "_check_permit_access"),
            ):
                with self.assertRaises(HTTPException) as ctx:
                    wf.renew_permit(10, MagicMock(), user)
                self.assertEqual(ctx.exception.status_code, 400, f"Status {bad_status!r} should be rejected")

        # Issued permit with inactive permit_type is rejected
        issued_src = dict(base_src, status="issued")
        with (
            patch.object(wf, "pool", fake_pool),
            patch.object(wf, "_get_permit_or_404", return_value=issued_src),
            patch.object(wf, "_check_permit_access"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                wf.renew_permit(10, MagicMock(), user)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("no longer active", ctx.exception.detail.lower())

    def test_renew_permit_validates_and_finalizes_valid_issued_permit(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.permits import routes as permit_routes
        from app.permits import workflow_and_inspections as wf
        from fastapi import HTTPException

        issued_src = {
            "id": 10,
            "permit_number": "PRM-2026-0010",
            "applicant_user_id": 7,
            "applicant_username": "alice",
            "permit_type_id": 1,
            "permit_use_id": 2,
            "permit_type_name": "Building",
            "permit_use_name": "Deck",
            "applicant_name": "Alice Smith",
            "applicant_email": "alice@example.com",
            "applicant_phone": "555-0100",
            "property_address": "123 Main St",
            "building_name": "",
            "suite_name": "",
            "parcel_id": "P-1",
            "owner_name": "Alice Smith",
            "contractor_id": 3,
            "contractor_name": "Acme Builders",
            "contractor_license": "LIC-99",
            "project_description": "Deck",
            "estimated_value": "5000",
            "project_name": "Backyard",
            "custom_data": {},
            "accepted_terms": True,
            "fee_amount": "$50.00",
            "permit_kind": "construction",
            "status": "issued",
        }
        t_row = (1, "Building", "construction", ["property_address"], [], [], "fixed_instant", 5000, 100, False)
        u_row = (2, "Deck", "$50.00")
        user = {"id": 7, "username": "alice", "role": "applicant", "permissions": ["permits.submit"]}

        class _RenewConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "FROM permits" in s:
                    res.fetchone.return_value = None
                elif "FROM permit_types" in s:
                    res.fetchone.return_value = t_row
                elif "FROM permit_uses" in s:
                    res.fetchone.return_value = u_row
                elif "INSERT INTO permits" in s:
                    res.fetchone.return_value = (42,)
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _RenewConn()

        # Missing accepted_terms fails _validate_submission_fields
        no_terms = dict(issued_src, accepted_terms=False)
        with (
            patch.object(wf, "pool", fake_pool),
            patch.object(wf, "_get_permit_or_404", return_value=no_terms),
            patch.object(wf, "_check_permit_access"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                wf.renew_permit(10, MagicMock(), user)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("terms", ctx.exception.detail.lower())

        # Valid issued permit succeeds, calls _finalize_permit_submission, and notifies reviewer
        finalized = MagicMock(return_value=[("reviewer@city.gov", "Building")])
        review_email_mock = MagicMock()
        new_permit = dict(issued_src, id=42, permit_number="PRM-2026-0042", status="submitted")
        with (
            patch.object(wf, "pool", fake_pool),
            patch.object(wf, "_get_permit_or_404", side_effect=[issued_src, new_permit]),
            patch.object(wf, "_check_permit_access"),
            patch.object(permit_routes, "_finalize_permit_submission", finalized),
            patch.object(wf, "_send_review_request_email", review_email_mock),
            patch.object(wf, "_resolve_applicant_email", return_value="alice@example.com"),
            patch.object(wf, "_build_payment_context", return_value={"payable": False}),
            patch.object(wf, "send_notification_email"),
            patch.object(wf, "send_direct_email"),
        ):
            out = wf.renew_permit(10, MagicMock(), user)
        self.assertEqual(out["id"], 42)
        finalized.assert_called_once()
        review_email_mock.assert_called_once()
