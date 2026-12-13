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

"""Regression tests and structural CI guards for Round 21 security review fixes."""

from __future__ import annotations

import io
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
API_APP = API_ROOT / "app"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

try:
    import fastapi  # noqa: F401
    from pydantic import ValidationError  # noqa: F401
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False

try:
    import psycopg  # noqa: F401
    import reportlab  # noqa: F401
    HAS_API_DEPS = HAS_FASTAPI
except ImportError:
    HAS_API_DEPS = False


class SecurityAuditRound21StaticTests(unittest.TestCase):
    def test_no_unbounded_storage_or_http_read_calls(self):
        """No route or service helper under api/app should call bare .read() on storage or HTTP streams."""
        allowed = {
            "api/app/auth.py",     # local secret file read
            "api/app/db.py",       # local secret file read
            "api/app/storage.py",  # S3ObjectResponse.read() wrapper itself
        }
        offenders: list[str] = []
        for path in sorted(API_APP.rglob("*.py")):
            rel = str(path.relative_to(ROOT))
            if rel in allowed:
                continue
            for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue
                if ".read()" in stripped:
                    offenders.append(f"{rel}:{idx}: {stripped}")
        self.assertEqual(offenders, [], f"Unbounded .read() calls found: {offenders}")

    def test_pdf_and_asset_responses_set_nosniff_and_private_cache_headers(self):
        packets_src = (API_APP / "agendas" / "packets_and_comments.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(packets_src.count('"X-Content-Type-Options": "nosniff"'), 2)
        self.assertGreaterEqual(packets_src.count('else "private, no-store"'), 2)

        forms_src = (API_APP / "forms.py").read_text(encoding="utf-8")
        self.assertIn('"X-Content-Type-Options": "nosniff"', forms_src)

        backlog_src = (API_APP / "agendas" / "backlog.py").read_text(encoding="utf-8")
        self.assertIn('"X-Content-Type-Options": "nosniff"', backlog_src)
        self.assertIn('"Cache-Control": "private, no-store"', backlog_src)

        item_docs_src = (API_APP / "agendas" / "item_documents.py").read_text(encoding="utf-8")
        self.assertIn('"X-Content-Type-Options": "nosniff"', item_docs_src)

        prefs_src = (API_APP / "agendas" / "preferences.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(prefs_src.count('"X-Content-Type-Options": "nosniff"'), 2)

    def test_validate_optional_email_helper(self):
        from app.blog_utils import validate_optional_email

        self.assertEqual(validate_optional_email(""), "")
        self.assertEqual(validate_optional_email("  resident@example.org  "), "resident@example.org")

        for bad in (
            "not-an-email",
            "a@b",
            "user@example.com, other@example.com",
            "user@example.com\r\nBcc: evil@example.com",
            "user@example.com\nX-Test: 1",
            "<script>@example.com",
            "a" * 250 + "@example.com",
        ):
            with self.assertRaises(ValueError, msg=f"Expected rejection for {bad!r}"):
                validate_optional_email(bad)


@unittest.skipUnless(HAS_FASTAPI, "FastAPI/Pydantic not installed in host Python")
class SecurityAuditRound21StorageRuntimeTests(unittest.TestCase):
    def test_read_object_limited_enforces_cap(self):
        from fastapi import HTTPException
        from app.storage import read_object_limited

        small = io.BytesIO(b"hello")
        self.assertEqual(read_object_limited(small, max_bytes=10), b"hello")

        exact = io.BytesIO(b"a" * 10)
        self.assertEqual(read_object_limited(exact, max_bytes=10), b"a" * 10)

        oversized = io.BytesIO(b"a" * 11)
        with self.assertRaises(HTTPException) as ctx:
            read_object_limited(oversized, max_bytes=10, detail="Too big")
        self.assertEqual(ctx.exception.status_code, 413)
        self.assertEqual(ctx.exception.detail, "Too big")


@unittest.skipUnless(HAS_API_DEPS, "API dependencies (fastapi/psycopg/reportlab) not installed in host Python")
class SecurityAuditRound21RuntimeTests(unittest.TestCase):

    def test_complaint_create_bounds_email_and_coordinates(self):
        from pydantic import ValidationError
        from app.complaints.helpers import ComplaintCreateIn

        ok = ComplaintCreateIn(
            complainant_name="Jane Resident",
            complainant_email="jane@example.org",
            conduct_description="Tall grass in front yard",
            latitude=45.083,
            longitude=-92.971,
        )
        self.assertEqual(ok.complainant_email, "jane@example.org")

        # Oversized conduct_description
        with self.assertRaises(ValidationError):
            ComplaintCreateIn(conduct_description="x" * 5001)

        # Oversized complainant_name
        with self.assertRaises(ValidationError):
            ComplaintCreateIn(complainant_name="n" * 201, conduct_description="desc")

        # Malformed or multi-recipient email
        for bad_email in ("not-an-email", "a@b.com, c@d.com", "a@b.com\r\nBcc: x@y.com"):
            with self.assertRaises(ValidationError):
                ComplaintCreateIn(complainant_email=bad_email, conduct_description="desc")

        # Out-of-range or non-finite coordinates
        for lat, lon in ((91.0, 0.0), (-91.0, 0.0), (0.0, 181.0), (math.nan, 0.0), (0.0, math.inf)):
            with self.assertRaises(ValidationError):
                ComplaintCreateIn(conduct_description="desc", latitude=lat, longitude=lon)

    def test_public_submission_email_validators(self):
        from pydantic import ValidationError
        from app.complaints.public import PublicWorkOrderIn
        from app.forms import FormSubmitIn
        from app.notices import NoticeResponseIn
        from app.records import FoiaRequestIn

        with self.assertRaises(ValidationError):
            PublicWorkOrderIn(description="Pothole", reporter_email="bad-email")
        with self.assertRaises(ValidationError):
            NoticeResponseIn(applicant_name="Alex", applicant_email="a@b.com,c@d.com")
        with self.assertRaises(ValidationError):
            FoiaRequestIn(requester_name="Alex", subject="Budget", requester_email="a@b.com\nBcc: x@y.com")
        with self.assertRaises(ValidationError):
            FormSubmitIn(submitter_email="not-valid")

        # Empty optional emails remain valid
        self.assertEqual(PublicWorkOrderIn(description="Pothole").reporter_email, "")
        self.assertEqual(NoticeResponseIn(applicant_name="Alex").applicant_email, "")
        self.assertEqual(FoiaRequestIn(requester_name="Alex", subject="Budget").requester_email, "")
        self.assertEqual(FormSubmitIn().submitter_email, "")

    def test_bounded_staff_and_public_adjacent_models(self):
        from pydantic import ValidationError
        from app.blog.helpers import CommentIn
        from app.codification.bulk_import import ImportUrlItem, ImportUrlsIn
        from app.complaints.helpers import ComplaintMessageIn, ComplaintPatchIn, NoticeOfViolationIn, ReinspectionIn
        from app.complaints.public import ComplaintSettingsIn, WorkOrderIn
        from app.notices import NoticeIn
        from app.records import RecordCreateIn

        with self.assertRaises(ValidationError):
            CommentIn(author_name="A", body="Hello", website="x" * 201)
        with self.assertRaises(ValidationError):
            ComplaintSettingsIn(ordinance_presets=["p"] * 201)
        with self.assertRaises(ValidationError):
            ImportUrlItem(url="https://example.com/" + "a" * 2050)
        with self.assertRaises(ValidationError):
            ImportUrlsIn(items=[ImportUrlItem(url="https://example.com/a.pdf")] * 201)
        with self.assertRaises(ValidationError):
            NoticeIn(title="x" * 301)
        with self.assertRaises(ValidationError):
            RecordCreateIn(title="x" * 301)
        with self.assertRaises(ValidationError):
            ComplaintPatchIn(status="x" * 33)
        with self.assertRaises(ValidationError):
            ReinspectionIn(notes="x" * 5001)
        with self.assertRaises(ValidationError):
            NoticeOfViolationIn(issuing_official="x" * 201, required_action="fix", compliance_deadline="2026-12-31")
        with self.assertRaises(ValidationError):
            ComplaintMessageIn(body="x" * 5001)
        with self.assertRaises(ValidationError):
            WorkOrderIn(description="fix", latitude=99.0)


if __name__ == "__main__":
    unittest.main()
