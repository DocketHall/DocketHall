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

"""What permit requests accept, and how often they may be sent."""

from __future__ import annotations

import unittest

from pydantic import ValidationError


class PermitRequestTests(unittest.TestCase):
    def test_permit_and_compliance_models_validate_emails(self):
        from app.modules.permits.models import (
            ComplianceProgramIn,
            ComplianceProgramPatch,
            PermitCreateIn,
            PermitDraftPatchIn,
            PermitPatchIn,
        )

        with self.assertRaises(ValueError):
            PermitCreateIn(permit_type_id=1, permit_use_id=1, applicant_email="not-an-email")
        with self.assertRaises(ValueError):
            PermitDraftPatchIn(applicant_email="bad\x00@example.com")
        with self.assertRaises(ValueError):
            PermitPatchIn(applicant_email="bad@@example.com")
        with self.assertRaises(ValueError):
            ComplianceProgramIn(property_address="100 Main St", local_agent_email="invalid")
        with self.assertRaises(ValueError):
            ComplianceProgramPatch(local_agent_email="invalid")

    def test_permit_rate_limit_rules(self):
        from app.limits import rate_limit

        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits"), ("/api/permits$", 10, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/42/submit"), ("/api/permits/*/submit$", 10, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/42/documents"), ("/api/permits/*/documents$", 20, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("GET", "/api/permits/public/catalog"), ("/api/permits/public/catalog", 60, 60))

    def test_permit_self_service_rate_limits_and_message_body_cap(self):
        from app.limits import rate_limit
        from app.modules.permits.models import PermitMessageIn

        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/12/inspections"), ("/api/permits/*/inspections$", 15, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/12/messages"), ("/api/permits/*/messages$", 20, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/12/renew"), ("/api/permits/*/renew$", 10, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/contractors/mine"), ("/api/permits/contractors/mine$", 10, 300))
        self.assertEqual(rate_limit.match_rate_limit_rule("PATCH", "/api/permits/contractors/mine"), ("/api/permits/contractors/mine$", 10, 300))

        with self.assertRaises(ValidationError):
            PermitMessageIn(body="x" * 20001)
