# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 27 security hardening regression tests."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import security_guard

try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401
    from pydantic import ValidationError

    _HAS_API_DEPS = True
except Exception:
    ValidationError = Exception  # type: ignore[assignment,misc]
    _HAS_API_DEPS = False


class TestRound27SecurityStaticTests(unittest.TestCase):
    def test_csv_and_report_exports_enforce_sql_limit(self) -> None:
        forms_src = (ROOT / "api" / "app" / "forms.py").read_text(encoding="utf-8")
        idx = forms_src.index("def export_submissions_csv(")
        self.assertIn("LIMIT 10000", forms_src[idx : idx + 2000])

        permits_src = (ROOT / "api" / "app" / "permits" / "routes.py").read_text(encoding="utf-8")
        idx = permits_src.index("def export_permits_csv(")
        export_body = permits_src[idx : idx + 3500]
        self.assertIn("LIMIT 10000", export_body)
        self.assertNotIn("list_permits(", export_body)

        reports_src = (ROOT / "api" / "app" / "permits" / "reports.py").read_text(encoding="utf-8")
        for fn_name in ("def _build_assessor_rows(", "def _build_inspector_rows("):
            idx = reports_src.index(fn_name)
            self.assertIn("LIMIT 10000", reports_src[idx : idx + 2500])

    def test_public_and_report_query_params_have_bounds(self) -> None:
        notices_src = (ROOT / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        for fn_name in ("def list_public_notices(", "def list_all_notices("):
            idx = notices_src.index(fn_name)
            sig = notices_src[idx : idx + 450]
            self.assertIn("max_length=", sig)

        renewals_src = (ROOT / "api" / "app" / "permits" / "fees_and_renewals.py").read_text(encoding="utf-8")
        idx = renewals_src.index("def list_upcoming_renewals(")
        self.assertIn("le=365", renewals_src[idx : idx + 350])

        reports_src = (ROOT / "api" / "app" / "permits" / "reports.py").read_text(encoding="utf-8")
        for fn_name in (
            "def get_assessor_report(",
            "def export_assessor_report_csv(",
            "def export_assessor_report_pdf(",
            "def get_inspector_report(",
            "def export_inspector_report_csv(",
            "def export_inspector_report_pdf(",
        ):
            idx = reports_src.index(fn_name)
            self.assertIn("max_length=", reports_src[idx : idx + 400])

    def test_nginx_production_and_demo_pdf_and_sse_parity(self) -> None:
        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        prod = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        demo = (ROOT / "web" / "nginx.demo.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )

        self.assertIn("zone=heavy_pdf:", prod)
        self.assertIn("agendas/public/[0-9]+/(packet|minutes)\\.pdf", prod)
        self.assertIn("limit_req zone=heavy_pdf", prod)

        for name, cfg in (("web/nginx.conf", prod), ("web/nginx.demo.conf", demo)):
            self.assertIn(
                "location = /api/ai/public/command/stream",
                cfg,
                f"{name} missing dedicated SSE location for /api/ai/public/command/stream",
            )
            idx = cfg.index("location = /api/ai/public/command/stream")
            block = cfg[idx : idx + 600]
            self.assertIn("proxy_buffering off;", block, f"{name} SSE block missing proxy_buffering off")

    def test_release_workflow_scans_images_with_trivy_before_push(self) -> None:
        wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("aquasec/trivy:0.58.2", wf)
        self.assertIn("--exit-code 1", wf)
        self.assertIn("--severity HIGH,CRITICAL", wf)
        self.assertIn("load: true", wf)
        self.assertIn("push: false", wf)

        # Both images are built, scanned and tested together before either is pushed.
        push_idx = wf.index("docker push")
        self.assertEqual(wf[:push_idx].count("load: true"), 2)
        self.assertEqual(wf[:push_idx].count("aquasec/trivy:0.58.2"), 2)
        self.assertLess(wf.index("Smoke-test built api + web containers"), push_idx)
        self.assertNotIn("aquasec/trivy", wf[push_idx:])

    def test_security_guard_catches_round27_regressions(self) -> None:
        # Check 16: unbounded dict/list on BaseModel and same-file subclass
        bad_complex = (
            "from pydantic import BaseModel\n\n"
            "class BaseIn(BaseModel):\n"
            "    payload: dict = {}\n\n"
            "class ChildIn(BaseIn):\n"
            "    items: list[dict] = []\n"
        )
        # Check 17: float without allow_inf_nan=False
        bad_float = (
            "from pydantic import BaseModel, Field\n\n"
            "class CoordIn(BaseModel):\n"
            "    lat: float = Field(0.0, ge=-90.0, le=90.0)\n"
        )
        # Check 18: unbounded /public str query param
        bad_public_query = (
            "from fastapi import APIRouter, Query\n"
            "router = APIRouter()\n\n"
            '@router.get("/api/demo/public")\n'
            "def list_pub(category: str | None = Query(None)):\n"
            "    return []\n"
        )

        with tempfile.TemporaryDirectory(dir=ROOT / "api" / "app") as tmp:
            p1 = pathlib.Path(tmp) / "bad_complex.py"
            p2 = pathlib.Path(tmp) / "bad_float.py"
            p3 = pathlib.Path(tmp) / "bad_public_query.py"
            p1.write_text(bad_complex, encoding="utf-8")
            p2.write_text(bad_float, encoding="utf-8")
            p3.write_text(bad_public_query, encoding="utf-8")

            f1 = security_guard.check_file(p1)
            f2 = security_guard.check_file(p2)
            f3 = security_guard.check_file(p3)

        self.assertTrue(any("BaseIn.payload" in f for f in f1), f"Expected BaseIn.payload finding, got {f1}")
        self.assertTrue(any("ChildIn.items" in f for f in f1), f"Expected ChildIn.items finding, got {f1}")
        self.assertTrue(any("CoordIn.lat" in f and "allow_inf_nan=False" in f for f in f2), f"Got {f2}")
        self.assertTrue(any("list_pub" in f and "category" in f for f in f3), f"Got {f3}")

    def test_security_guard_passes_repo(self) -> None:
        self.assertEqual(security_guard.main(), 0)


@unittest.skipUnless(_HAS_API_DEPS, "API dependencies (fastapi/psycopg/pydantic) not installed in host Python")
class TestRound27SecurityRuntimeTests(unittest.TestCase):
    def test_validate_jsonb_payload_enforces_size_depth_and_key_caps(self) -> None:
        from app.permits.models import validate_jsonb_payload

        # Valid payload passes
        ok = validate_jsonb_payload({"a": [1, 2, {"b": "ok"}]})
        self.assertEqual(ok["a"][2]["b"], "ok")

        # Oversized payload (> 64 KB) rejected
        with self.assertRaises(ValueError):
            validate_jsonb_payload({"blob": "x" * (65 * 1024)})

        # Excessive nesting depth (> 8) rejected
        nested: dict = {"leaf": 1}
        for _ in range(10):
            nested = {"child": nested}
        with self.assertRaises(ValueError):
            validate_jsonb_payload(nested)

        # Too many top-level keys (> 100) rejected
        too_many_keys = {f"k{i}": i for i in range(101)}
        with self.assertRaises(ValueError):
            validate_jsonb_payload(too_many_keys)

    def test_clean_planning_data_caps_strings_and_abutting_owners(self) -> None:
        from fastapi import HTTPException

        from app.permits.helpers import _clean_planning_data

        raw = {
            "zoning_district": "Z" * 500,
            "conditions_of_approval": "C" * 12000,
            "abutting_owners": [
                {"name": "N" * 500, "address": "A" * 1000, "parcel_id": "X" * 500} for _ in range(5)
            ],
        }
        cleaned = _clean_planning_data(raw)
        self.assertLessEqual(len(cleaned["zoning_district"]), 200)
        self.assertLessEqual(len(cleaned["conditions_of_approval"]), 10000)
        self.assertEqual(len(cleaned["abutting_owners"]), 5)
        self.assertLessEqual(len(cleaned["abutting_owners"][0]["name"]), 200)
        self.assertLessEqual(len(cleaned["abutting_owners"][0]["address"]), 200)
        self.assertLessEqual(len(cleaned["abutting_owners"][0]["parcel_id"]), 200)

        with self.assertRaises(HTTPException) as ctx:
            _clean_planning_data({"abutting_owners": [{"name": "N"} for _ in range(501)]})
        self.assertEqual(ctx.exception.status_code, 400)

    def test_bounded_complex_models_reject_oversized_collections(self) -> None:
        from app.agendas.models import AgendaPreferencesIn, ItemPatch, ReorderItemsIn
        from app.ai_assistant.routes import AiPendingActionIn
        from app.blog.helpers import PostIn
        from app.forms import FormSubmitIn
        from app.integrations import ModuleNotificationsIn
        from app.permits.models import InspectionIn, PermitCreateIn, PermitTypeIn
        from app.permits.workflow_and_inspections import PermitWatchersIn
        from app.registry import ModuleToggleIn

        with self.assertRaises(ValidationError):
            PermitCreateIn(permit_type_id=1, custom_data={"big": "x" * (65 * 1024)})
        with self.assertRaises(ValidationError):
            PermitTypeIn(name="Fence", custom_fields=[{"k": "v"}] * 101)
        with self.assertRaises(ValidationError):
            InspectionIn(inspection_type="Final", checklist=[{"item": "a"}] * 201)
        with self.assertRaises(ValidationError):
            AiPendingActionIn(tool="create_task", args={"blob": "x" * (33 * 1024)})
        with self.assertRaises(ValidationError):
            ItemPatch(minutes_roll_call=[{"member": "a"}] * 101)
        with self.assertRaises(ValidationError):
            ReorderItemsIn(item_ids=list(range(501)))
        with self.assertRaises(ValidationError):
            AgendaPreferencesIn(categories=["cat"] * 101)
        with self.assertRaises(ValidationError):
            PostIn(title="News", body="Hello", tags=["t"] * 51)
        with self.assertRaises(ValidationError):
            PermitWatchersIn(user_ids=list(range(101)))
        with self.assertRaises(ValidationError):
            FormSubmitIn(responses={f"f{i}": "v" for i in range(201)})
        with self.assertRaises(ValidationError):
            ModuleNotificationsIn(rules={"r" + str(i): True for i in range(101)})
        with self.assertRaises(ValidationError):
            ModuleToggleIn(enabled=True, features={"f" + str(i): True for i in range(101)})

    def test_finite_float_models_reject_nan_and_inf(self) -> None:
        from app.ai_assistant.routes import AiConfigIn
        from app.complaints.helpers import ComplaintCreateIn
        from app.directory import LocationIn
        from app.payments.bills import LateFeeIn
        from app.permits.fees_and_renewals import FeeCalculateIn
        from app.permits.models import FeeEntryIn, ParcelIn
        from app.permits.reports import LedgerConfigIn
        from app.utilities import UtilitySettingsIn

        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValidationError):
                ParcelIn(parcel_id="123", latitude=bad)
            with self.assertRaises(ValidationError):
                FeeEntryIn(description="Permit fee", amount_dollars=bad)
            with self.assertRaises(ValidationError):
                FeeCalculateIn(valuation_dollars=bad)
            with self.assertRaises(ValidationError):
                LedgerConfigIn(city_fee_split=bad)
            with self.assertRaises(ValidationError):
                AiConfigIn(daily_spend_limit_usd=bad)
            with self.assertRaises(ValidationError):
                UtilitySettingsIn(late_penalty_pct=bad)
            with self.assertRaises(ValidationError):
                ComplaintCreateIn(latitude=bad)
            with self.assertRaises(ValidationError):
                LocationIn(name="City Hall", latitude=bad)
            with self.assertRaises(ValidationError):
                LateFeeIn(bill_type="citation", percent_fee=bad)


if __name__ == "__main__":
    unittest.main()
