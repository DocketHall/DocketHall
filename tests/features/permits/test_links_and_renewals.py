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

import pytest

from tests.support.paths import REPO
from tests.support.payments import ok, sql
from tests.support.permits import permit_with_status, set_status
from tests.support.rows import row
from tests.support.questions import agree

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


def renew(client, permit):
    return agree(client, "POST", f"/api/permits/{permit['id']}/renew")


@pytest.mark.parametrize("status", ["approved", "issued", "closed", "expired", "draft", "submitted", "under_review", "needs_info", "denied", "withdrawn"])
def test_only_finished_or_running_permits_are_renewed(admin_client, applicant_client, status):
    permit = permit_with_status(admin_client, applicant_client, status)
    assert renew(applicant_client, permit).status_code == (201 if status in ("approved", "issued", "closed", "expired") else 400)


@pytest.mark.parametrize("table", ["permit_types", "permit_uses"])
def test_a_permit_is_not_renewed_once_its_type_or_use_is_retired(admin_client, applicant_client, table):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    row = permit["permit_type_id" if table == "permit_types" else "permit_use_id"]
    sql(f"UPDATE {table} SET is_active = FALSE WHERE id = %s", row)
    res = renew(applicant_client, permit)
    assert (res.status_code, "no longer active" in res.text) == (400, True)


def test_a_renewal_must_meet_the_rules_of_today(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    sql("UPDATE permit_types SET required_fields = '[\"parcel_id\"]' WHERE id = %s", permit["permit_type_id"])
    res = renew(applicant_client, permit)
    assert (res.status_code, "Parcel Number" in res.text) == (400, True)


@pytest.mark.parametrize("status", ["submitted", "approved", "issued", "closed", "withdrawn", "expired", "denied", "revoked", "cancelled"])
def test_a_permit_is_renewed_again_only_after_the_last_renewal_ended(admin_client, applicant_client, status):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    set_status(ok(renew(applicant_client, permit), 201), status)
    # A revoked renewal is final: the applicant is sent to the office.
    expected = 409 if status in ("submitted", "approved", "issued") else 403 if status == "revoked" else 201
    assert renew(applicant_client, permit).status_code == expected


class LinksAndRenewalsTests(unittest.TestCase):
    def test_permit_link_post_is_rate_limited(self):
        rl = _load_module("app._rate_limit_r118", "api/app/rate_limit.py")
        rule = rl.match_rate_limit_rule("POST", "/api/permits/42/links")
        self.assertIsNotNone(rule)
        self.assertEqual(rule[0], "/api/permits/links")
        self.assertGreater(rule[1], 0)
        self.assertGreater(rule[2], 0)

    def test_renew_permit_validates_and_finalizes_valid_issued_permit(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.permits import applications
        from app.modules.permits import renewals as wf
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
            "estimated_value": "$5,000.00",
            "estimated_value_cents": 500000,
            "project_name": "Backyard",
            "custom_data": {},
            "accepted_terms": True,
            "fee_amount_cents": 5000,
            "permit_kind": "construction",
            "status": "issued",
            "expires_at": None,
        }
        t_row = row(
            id=1, name="Building", kind="construction", required_fields=["property_address"], custom_fields=[],
            workflow_template=[], pricing_mode="fixed_instant", base_fee_cents=5000, state_surcharge_cents=100,
            auto_issue_on_payment=False,
        )
        u_row = row(id=2, name="Deck", fee_amount_cents=5000, fee_is_yearly=False, upfront_fee_cents=None, escrow_cents=0)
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
                    res.fetchone.return_value = row(id=42)
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _RenewConn()

        # Missing accepted_terms fails validate_submission_fields
        no_terms = dict(issued_src, accepted_terms=False)
        with (
            patch.object(wf, "pool", fake_pool),
            patch.object(wf, "get_permit_or_404", return_value=no_terms),
            patch.object(wf, "check_permit_access"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                wf.renew_permit(10, user)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("terms", ctx.exception.detail[0]["msg"])

        # Valid issued permit succeeds, calls finalize_permit_submission, and notifies reviewer
        finalized = MagicMock(return_value=[("reviewer@city.gov", "Building")])
        review_email_mock = MagicMock()
        new_permit = dict(issued_src, id=42, permit_number="PRM-2026-0042", status="submitted")
        with (
            patch.object(wf, "pool", fake_pool),
            patch.object(wf, "get_permit_or_404", side_effect=[issued_src, new_permit]),
            patch.object(wf, "check_permit_access"),
            patch.object(applications, "finalize_permit_submission", finalized),
            patch.object(wf, "send_review_request_email", review_email_mock),
            patch.object(wf, "resolve_applicant_email", return_value="alice@example.com"),
            patch.object(wf, "build_payment_context", return_value={"payable": False}),
            patch.object(wf, "send_notification_email"),
            patch.object(wf, "send_direct_email"),
            patch.object(wf, "ask_first"),
        ):
            out = wf.renew_permit(10, user)
        self.assertEqual(out["id"], 42)
        finalized.assert_called_once()
        review_email_mock.assert_called_once()
