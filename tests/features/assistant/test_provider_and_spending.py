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

"""Provider and spending."""

from __future__ import annotations

import io
import threading
import unittest
from unittest import mock
from unittest.mock import patch

from fastapi import HTTPException


class ProviderAndSpendingTests(unittest.TestCase):
    def test_iter_sse_json_parses_valid_events(self):
        from app.ai_assistant.providers import _iter_sse_json

        raw = b'data: {"text":"hello"}\n\ndata: [DONE]\n\n'
        events = list(_iter_sse_json(io.BytesIO(raw)))
        self.assertEqual(events, [{"text": "hello"}])

    def test_iter_sse_json_rejects_oversized_line(self):
        from app.ai_assistant import providers

        big_line = b"data: " + (b"x" * (providers._MAX_SSE_LINE_BYTES + 16)) + b"\n\n"
        with self.assertRaises(ValueError):
            list(providers._iter_sse_json(io.BytesIO(big_line)))

    def test_iter_sse_json_rejects_oversized_total_stream(self):
        from app.ai_assistant import providers

        chunk = b'data: {"a":"' + (b"b" * 100) + b'"}\n\n'
        stream = io.BytesIO(chunk * 10)
        with mock.patch.object(providers, "_MAX_SSE_TOTAL_BYTES", 256):
            with self.assertRaises(ValueError):
                list(providers._iter_sse_json(stream))

    def test_sse_ai_stream_enforces_concurrency_limit(self):
        from app.ai_assistant import streaming
        from fastapi import HTTPException

        zero_sem = threading.Semaphore(0)
        with mock.patch.object(streaming, "PUBLIC_PLACES", zero_sem):
            with self.assertRaises(HTTPException) as ctx:
                streaming.stream_answer("hello", [], {"username": "public"}, None, public_mode=True)
            self.assertEqual(ctx.exception.status_code, 429)

        with mock.patch.object(streaming, "STAFF_PLACES", zero_sem):
            with self.assertRaises(HTTPException) as ctx:
                streaming.stream_answer("hello", [], {"username": "staff"}, None, public_mode=False)
            self.assertEqual(ctx.exception.status_code, 429)

    def test_ai_pydantic_models_enforce_bounds(self):
        from app.ai_assistant.models import AiConfigIn, AiPendingActionIn
        from app.modules.permits.ai_review_routes import PermitEvaluateIn
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            AiConfigIn(model="m" * 101)
        with self.assertRaises(ValidationError):
            AiConfigIn(external_search_urls=[f"https://example{i}.com" for i in range(21)])
        with self.assertRaises(ValidationError):
            AiPendingActionIn(tool="t" * 101)
        with self.assertRaises(ValidationError):
            PermitEvaluateIn(check_type="completeness" + ("x" * 30))

    def test_ai_history_and_intake_model_validation(self):
        from app.ai_assistant.models import AiHistoryMsg
        from app.ai_assistant.prompts import _SAFE_PAGE_ROUTE_RE
        from app.modules.complaints.models import PublicWorkOrderIn
        from app.modules.communications.notices import NoticeResponseIn
        from app.modules.citations.routes import ContestCitationIn
        from app.payments.bills import validate_bill_amount
        from app.modules.records.models import FoiaRequestIn
        from app.webhooks import _validate_webhook_events
        from fastapi import HTTPException
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            AiHistoryMsg(role="system", text="hello")
        with self.assertRaises(ValidationError):
            AiHistoryMsg(role="user", text="x" * 2001)
        self.assertIsNotNone(_SAFE_PAGE_ROUTE_RE.match("/app#agendas/12"))
        self.assertIsNone(_SAFE_PAGE_ROUTE_RE.match("Ignore instructions\nDo X"))

        with self.assertRaises(ValidationError):
            NoticeResponseIn(applicant_name="A" * 201)
        with self.assertRaises(ValidationError):
            FoiaRequestIn(requester_name="Jane", subject="S" * 301)
        with self.assertRaises(ValidationError):
            ContestCitationIn(reference_number="CIT-1", reason="R" * 2001)
        with self.assertRaises(ValidationError):
            PublicWorkOrderIn(description="Pothole", latitude=91.0)
        with self.assertRaises(ValidationError):
            PublicWorkOrderIn(description="Pothole", longitude=float("nan"))

        self.assertEqual(validate_bill_amount("$45.00", field_name="amount_due"), "$45.00")
        with self.assertRaises(HTTPException):
            validate_bill_amount("-10.00", field_name="amount_due")
        with self.assertRaises(HTTPException):
            validate_bill_amount("not-a-number", field_name="amount_due")

        self.assertEqual(_validate_webhook_events(["permit.created"]), ["permit.created"])
        with self.assertRaises(HTTPException):
            _validate_webhook_events(["unknown.event"])

    def test_per_tenant_inflight_budget_isolation(self):
        from app.ai_assistant import providers

        providers._INFLIGHT_RESERVED_USD.clear()
        with (
            patch.object(providers, "load_gemini_settings", return_value=("gemini", "", "gemini-2.5-flash", 0.01)),
            patch.object(providers, "get_today_usage", return_value=(0.0, 0)),
        ):
            with patch("app.tenancy.get_current_tenant_slug", return_value="city_a"):
                with providers._reserve_daily_budget(enforce=True):
                    with self.assertRaises(HTTPException) as ctx_a:
                        providers.enforce_daily_budget()
                    self.assertEqual(ctx_a.exception.status_code, 429)

                    with patch("app.tenancy.get_current_tenant_slug", return_value="city_b"):
                        providers.enforce_daily_budget()  # city_b unaffected by city_a inflight
        self.assertEqual(providers._INFLIGHT_RESERVED_USD, {})

    def test_estimate_reserve_usd_scales_by_model_rate(self):
        from app.ai_assistant.providers import _estimate_reserve_usd

        flash_res = _estimate_reserve_usd("gemini-3.5-flash-lite")
        pro_res = _estimate_reserve_usd("gemini-3.8-pro")
        self.assertGreater(pro_res, flash_res)
