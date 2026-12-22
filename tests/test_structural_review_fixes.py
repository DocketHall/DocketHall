# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Unit and script regression tests for structural code-review fixes (C5, C6, C7, H1, H2, H3)."""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

HAS_FASTAPI = importlib.util.find_spec("fastapi") is not None


class StructuralInfraAndScriptTests(unittest.TestCase):
    def test_c5_nginx_trusted_proxies_script_validation(self) -> None:
        script = ROOT / "web" / "05-trusted-proxies.sh"
        self.assertTrue(script.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            # Copy script with /tmp replaced by tmpdir so we can execute it isolated on host
            patched = Path(tmpdir) / "05-trusted-proxies.sh"
            patched.write_text(
                script.read_text(encoding="utf-8")
                .replace('GEO_CONF="/tmp/trusted_proxy_geo.conf"', f'GEO_CONF="{tmpdir}/geo.conf"')
                .replace('REALIP_CONF="/tmp/trusted_real_ip.conf"', f'REALIP_CONF="{tmpdir}/realip.conf"'),
                encoding="utf-8",
            )

            # Default (gateway untrusted, no WEB_TRUSTED_PROXIES) -> empty files
            proc = subprocess.run(
                ["sh", str(patched)],
                env={"PATH": os.environ.get("PATH", ""), "TRUST_DOCKER_HOST_GATEWAY": "false"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual((Path(tmpdir) / "geo.conf").read_text(encoding="utf-8"), "")
            self.assertEqual((Path(tmpdir) / "realip.conf").read_text(encoding="utf-8"), "")

            # Valid explicit IPv4, CIDR, IPv6 -> rendered & deduplicated
            proc_ok = subprocess.run(
                ["sh", str(patched)],
                env={
                    "PATH": os.environ.get("PATH", ""),
                    "TRUST_DOCKER_HOST_GATEWAY": "false",
                    "WEB_TRUSTED_PROXIES": "10.10.1.5, 198.51.100.0/24, 10.10.1.5, 2001:db8::1/128",
                },
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_ok.returncode, 0, proc_ok.stderr)
            geo = (Path(tmpdir) / "geo.conf").read_text(encoding="utf-8")
            realip = (Path(tmpdir) / "realip.conf").read_text(encoding="utf-8")
            self.assertEqual(
                geo.splitlines(),
                ["10.10.1.5 1;", "198.51.100.0/24 1;", "2001:db8::1/128 1;"],
            )
            self.assertEqual(
                realip.splitlines(),
                [
                    "set_real_ip_from 10.10.1.5;",
                    "set_real_ip_from 198.51.100.0/24;",
                    "set_real_ip_from 2001:db8::1/128;",
                ],
            )

            # Reject wildcards and malformed addresses
            for bad in ("*", "0.0.0.0/0", "::/0", "0.0.0.0", "::", "999.1.1.1", "10.0.0.1;evil"):
                proc_bad = subprocess.run(
                    ["sh", str(patched)],
                    env={"PATH": os.environ.get("PATH", ""), "WEB_TRUSTED_PROXIES": bad},
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(proc_bad.returncode, 0, f"Expected failure for {bad}")

    def test_c5_stack_and_installer_gateway_trust_posture(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        demo = (ROOT / "docker-compose.demo.yml").read_text(encoding="utf-8")
        installer = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")

        self.assertIn('TRUST_DOCKER_HOST_GATEWAY: "${TRUST_DOCKER_HOST_GATEWAY:-false}"', stack)
        self.assertIn('TRUST_DOCKER_HOST_GATEWAY: "${TRUST_DOCKER_HOST_GATEWAY:-true}"', demo)
        self.assertIn("PartOf=docker.service", installer)
        self.assertIn('TRUST_DOCKER_HOST_GATEWAY "${TRUST_DOCKER_HOST_GATEWAY:-true}"', installer)

    def test_c6_c7_release_key_upgrade_and_multicity_env_isolation(self) -> None:
        key_file = ROOT / "scripts" / "release-signing-key.asc"
        self.assertTrue(key_file.is_file())
        self.assertIn("-----BEGIN PGP PUBLIC KEY BLOCK-----", key_file.read_text(encoding="utf-8"))

        upgrade = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        self.assertNotIn("FETCH_HEAD", upgrade)
        self.assertIn('REMOTE_REF="$(verified_release_ref "$UPGRADE_BRANCH" HEAD)"', upgrade)
        self.assertIn('git merge --ff-only "$REMOTE_REF"', upgrade)
        self.assertIn("update_persisted_tag", upgrade)

        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertIn('if [ -n "${CIVICDESK_UPGRADE_COMMIT:-}" ]; then', deploy)
        self.assertNotIn('[ -n "${CIVICDESK_UPGRADE_COMMIT:-}" ] && [ "$CIVICDESK_TAG" = "latest" ]', deploy)
        self.assertIn("/etc/civicdesk/${CIVICDESK_SECRET_PREFIX}initial-admin-password", deploy)

        # Functional bash test: load_stack_env_defaults preserves caller vars & CIVICDESK_UPGRADE_COMMIT overrides pinned tag
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / "upgrade.env"
            env_path.write_text(
                "APP_BASE_URL=https://primary.example.gov\n"
                "CIVICDESK_TAG=sha-1111111111111111111111111111111111111111\n"
                "STORAGE_BACKEND=s3\n",
                encoding="utf-8",
            )
            harness = (
                "set -euo pipefail\n"
                + deploy.split("# 1. Swarm mode", 1)[0]
                + '\nprintf "%s|%s|%s\\n" "${APP_BASE_URL:-}" "${CIVICDESK_TAG:-}" "${STORAGE_BACKEND:-}"\n'
            )
            new_sha = "2222222222222222222222222222222222222222"
            proc = subprocess.run(
                ["bash", "-c", harness],
                cwd=str(ROOT),
                env={
                    "PATH": os.environ.get("PATH", ""),
                    "CIVICDESK_ENV_FILE": str(env_path),
                    "CIVICDESK_UPGRADE_COMMIT": new_sha,
                    "APP_BASE_URL": "https://override.example.gov",
                },
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.strip(),
                f"https://override.example.gov|sha-{new_sha}|s3",
            )


@unittest.skipUnless(HAS_FASTAPI, "Requires FastAPI in Python environment")
class StructuralPaymentsUnitTests(unittest.TestCase):
    def test_h2_parse_cents_prose_and_precision_safety(self) -> None:
        from app.payments.schema import _parse_cents

        self.assertEqual(_parse_cents("$50.00"), 5000)
        self.assertEqual(_parse_cents("50.00"), 5000)
        self.assertEqual(_parse_cents("$50.00 + $100.00 deposit"), 15000)
        self.assertEqual(_parse_cents("50.00 + 25.00"), 7500)
        self.assertEqual(_parse_cents("$50.00 for 4 hours"), 5000)
        self.assertEqual(_parse_cents("$25.00 (ages 6-12)"), 2500)
        self.assertEqual(_parse_cents("$75.00 (Ord. 12.04)"), 7500)
        self.assertEqual(_parse_cents("Fee is $50."), 5000)
        self.assertEqual(_parse_cents("12.345"), 0)
        self.assertEqual(_parse_cents("$12.345"), 0)
        self.assertEqual(_parse_cents("-$50.00"), 0)
        self.assertEqual(_parse_cents("-50.00"), 0)
        self.assertEqual(_parse_cents("Ages 6+ (12 sessions)"), 0)

    def test_h1_mark_item_paid_handles_mid_checkout_bill_increase_and_overpayment(self) -> None:
        from app.payments import stripe_routes as sr

        class _BillConn:
            def __init__(self, due: str, paid: str):
                self.due = due
                self.paid = paid
                self.bill_updates: list[tuple] = []
                self.tx_inserts: list[tuple] = []

            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "SELECT amount_due, amount_paid FROM municipal_bills" in s:
                    res.fetchone.return_value = (self.due, self.paid)
                elif "INSERT INTO stripe_processed_sessions" in s:
                    res.fetchone.return_value = (params[0],)
                elif "UPDATE municipal_bills SET payment_status" in s:
                    self.bill_updates.append(params)
                    res.fetchone.return_value = ("UTL-2026-0001", "citation", "")
                elif "INSERT INTO bill_transactions" in s:
                    self.tx_inserts.append(params)
                return res

        # 1. Mid-checkout late fee increased due from $100.00 to $115.00; Stripe collected $100.00 (10000c)
        c_inc = _BillConn("$115.00", "$0.00")
        self.assertTrue(sr._mark_item_paid(c_inc, "bill", 42, "cs_test_inc", paid_amount_cents=10000))
        self.assertEqual(c_inc.bill_updates[0][0], "partial")
        self.assertEqual(c_inc.bill_updates[0][1], "$100.00")
        self.assertEqual(c_inc.tx_inserts[0], (42, 10000, "cs_test_inc"))

        # 2. Mid-checkout reduction lowered due to $80.00; Stripe collected $100.00 (10000c) -> exact 10000c recorded
        c_over = _BillConn("$80.00", "$0.00")
        self.assertTrue(sr._mark_item_paid(c_over, "bill", 43, "cs_test_over", paid_amount_cents=10000))
        self.assertEqual(c_over.bill_updates[0][0], "paid")
        self.assertEqual(c_over.bill_updates[0][1], "$100.00")
        self.assertEqual(c_over.tx_inserts[0], (43, 10000, "cs_test_over"))


if __name__ == "__main__":
    unittest.main()
