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

"""Deployment."""

from __future__ import annotations

import json
import os
import pathlib
import re

import pytest
import yaml
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support.nginx import read_nginx_config

from tests.support.paths import REPO, stylesheet

ROOT = REPO

REPO_ROOT = REPO

def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

WEB = REPO / "web"

def _directives(conf: str) -> dict[str, list[str]]:
    policy = re.search(r'Content-Security-Policy "([^"]+)"', (WEB / conf).read_text(encoding="utf-8")).group(1)
    parts = [p.split() for p in policy.split(";") if p.strip()]
    return {p[0]: p[1:] for p in parts}

def _rule_offset(css: str, selector: str) -> float:
    block = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css).group(1)
    assert "position: sticky" in block, selector
    return float(re.search(r"\btop:\s*([\d.]+)rem", block).group(1))


class DeploymentTests(unittest.TestCase):
    def test_nginx_hardening(self):
        prod = read_nginx_config("web/nginx.conf")
        demo = read_nginx_config("web/nginx.demo.conf")
        headers = (ROOT / "web" / "security_headers.conf").read_text(encoding="utf-8")

        # The general limit is 1m, raised only on backup/upload routes
        self.assertIn("client_max_body_size 1m;", prod)
        self.assertIn("set_real_ip_from 127.0.0.1;", prod)
        self.assertNotIn("set_real_ip_from 10.0.0.0/8;", prod)
        self.assertNotIn("set_real_ip_from 172.16.0.0/12;", prod)
        self.assertNotIn("set_real_ip_from 192.168.0.0/16;", prod)
        self.assertIn("geo $realip_remote_addr $trusted_proxy", prod)
        self.assertIn('proxy_set_header X-Tenant-Slug     "";', prod)
        self.assertIn("proxy_set_header X-Forwarded-For   $remote_addr;", prod)
        self.assertNotIn("$proxy_add_x_forwarded_for", prod)
        self.assertIn("location = /api/ready", prod)
        self.assertIn("auth_request /_auth;", prod)

        self.assertIn("real_ip_header X-Forwarded-For;", demo)
        self.assertIn('proxy_set_header X-Tenant-Slug     "";', demo)
        self.assertNotIn("$proxy_add_x_forwarded_for", demo)

        self.assertIn("Strict-Transport-Security", headers)
        self.assertIn("object-src 'none'", headers)
        self.assertIn("base-uri 'self'", headers)
        self.assertIn("form-action 'self'", headers)

    def test_nginx_conf_hardening(self) -> None:
        conf = read_nginx_config("web/nginx.conf")
        self.assertIn("server_tokens off;", conf)
        self.assertNotIn("172.16.0.0/12", conf)
        self.assertNotIn("10.0.0.0/8", conf)

        auth_idx = conf.index("location = /_auth {")
        auth_block = conf[auth_idx : auth_idx + 450]
        self.assertIn("proxy_set_header X-Real-IP         $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-For   $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_proto;", auth_block)

    def test_release_workflow_scans_images_with_trivy_before_push(self) -> None:
        wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("aquasec/trivy:0.58.2", wf)
        self.assertIn("--exit-code 1", wf)
        self.assertIn("--severity HIGH,CRITICAL", wf)
        self.assertIn("load: true", wf)
        self.assertIn("push: false", wf)

        # Both images are built, scanned and tested, for every processor, before any is pushed.
        push_idx = wf.index("docker push")
        self.assertEqual(wf[:push_idx].count("load: true"), 2)
        self.assertEqual(wf[:push_idx].count("aquasec/trivy:0.58.2"), 2)
        self.assertLess(wf.index("Smoke-test built api + web containers"), push_idx)
        self.assertNotIn("aquasec/trivy", wf[push_idx:])
        self.assertIn("\n  publish:\n    needs: build\n", wf)

    def test_every_processor_the_installer_accepts_gets_a_signed_image(self) -> None:
        wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        built = re.findall(r"- arch: (\w+)\n", wf)
        self.assertEqual(built, ["amd64", "arm64"])
        self.assertEqual(wf.count(f"for arch in {' '.join(built)}; do"), 2)  # loaded, and put under one name
        self.assertIn("x86_64|amd64|aarch64|arm64) ;;", (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8"))
        # The name that servers and people use appears only once its digest is signed.
        self.assertLess(wf.index("cosign sign"), wf.index('-t "${image}:${TAG}"'))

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

    def test_policy_allows_pdf_previews_and_meeting_audio(self):
        for conf in ("security_headers.conf", "security_headers.demo.conf"):
            with self.subTest(conf=conf):
                policy = _directives(conf)
                self.assertIn("blob:", policy["frame-src"])
                self.assertIn("https:", policy["media-src"])
                self.assertIn("'self'", policy["media-src"])
                # Neither exception may reach scripts, plugins or framing by other sites
                self.assertNotIn("blob:", policy["script-src"])
                self.assertNotIn("https:", policy["script-src"])
                self.assertEqual(policy["object-src"], ["'none'"])
                self.assertEqual(policy["frame-ancestors"], ["'self'"])

    def test_public_document_archive_reaches_the_api(self):
        for conf in ("nginx.conf", "nginx.demo.conf"):
            with self.subTest(conf=conf):
                text = read_nginx_config(f"web/{conf}")
                self.assertRegex(text, r"location (~ \^/api/\([^)]*\bpdf\b[^)]*\)/|/api/) \{")

    def test_sticky_panels_clear_the_workspace_header(self):
        css = stylesheet()
        header = float(re.search(r"scroll-padding-top:\s*([\d.]+)rem", css).group(1))
        for selector in (".code-lib-bulk-bar", ".permit-summary-card"):
            with self.subTest(selector=selector):
                self.assertGreaterEqual(_rule_offset(css, selector), header)

    def test_body_is_not_a_scroll_container(self):
        css = stylesheet()
        body = re.search(r"\nbody \{([^}]*)\}", css).group(1)
        self.assertNotRegex(body, r"overflow(-x)?:\s*(hidden|auto|scroll)")


class Deployment2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        if rel_path in ("web/nginx.conf", "web/nginx.demo.conf"):
            return read_nginx_config(rel_path)
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_nginx_rate_limits_and_crawler_tenant_header_scrubbing(self):
        """nginx.conf must scrub X-Tenant-Slug on crawler rewrites and rate-limit public routes."""
        nginx_src = self._read("web/nginx.conf")
        # Crawler share-card block in nginx_rate_limits.conf must scrub X-Tenant-Slug
        rl_src = self._read("web/nginx_rate_limits.conf")
        share_idx = rl_src.index("public/share-card")
        crawler_block = rl_src[share_idx : share_idx + 600]
        self.assertIn('proxy_set_header X-Tenant-Slug     "";', crawler_block)

        # Missing public endpoints must be covered by limit_req locations
        for pattern in (
            "complaints/public|",
            "calendar/programs/registrations/public-lookup",
            r"payments/public/bills/[^/]+/receipt\.pdf",
            r"codification/public/full\.pdf",
        ):
            self.assertIn(pattern, nginx_src, f"nginx.conf missing rate-limit coverage for {pattern}")

    def test_nginx_configs_preserve_forwarded_proto_and_cap_public_bodies(self):
        """Both nginx configs must map $forwarded_proto consistently, cap public bodies, and rate-limit program lookup."""
        prod = self._read("web/nginx.conf")
        self.assertIn("geo $realip_remote_addr $trusted_proxy", prod)
        self.assertIn('map "$trusted_proxy:$http_x_forwarded_proto" $forwarded_proto', prod)
        self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_proto;", prod)
        self.assertNotIn("proxy_set_header X-Forwarded-Proto $scheme;", prod)
        self.assertIn("client_max_body_size 128k;", prod)

        demo = self._read("web/nginx.demo.conf")
        self.assertIn("geo $realip_remote_addr $trusted_proxy", demo)
        self.assertIn('map "$trusted_proxy:$http_x_forwarded_proto" $forwarded_proto', demo)
        self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_proto;", demo)
        self.assertNotIn("proxy_set_header X-Forwarded-Proto $scheme;", demo)
        self.assertIn("calendar/programs/registrations/public-lookup", demo)

    def test_nginx_prod_and_demo_security_parity(self):
        """Verify nginx.conf mail-webhook cap / share-card throttling and nginx.demo.conf parity."""
        prod = self._read("web/nginx.conf")
        self.assertIn("location = /api/utilities/mail-webhook", prod)
        self.assertIn("public/share-card", prod)

        demo = self._read("web/nginx.demo.conf")
        self.assertIn("location = /api/ready", demo)
        self.assertIn("auth_request /_auth;", demo)
        self.assertIn("codification/sections/[0-9]+/pdf", demo)
        self.assertIn(r"blog/rss\.xml", demo)
        self.assertIn("public/share-card", demo)
        self.assertIn("client_max_body_size 128k;", demo)
        # Share-card location block in nginx_rate_limits.conf must strip client X-Tenant-Slug
        rl_src = self._read("web/nginx_rate_limits.conf")
        share_idx = rl_src.index("public/share-card")
        share_block = rl_src[share_idx : share_idx + 600]
        self.assertIn('proxy_set_header X-Tenant-Slug     "";', share_block)
        self.assertIn("proxy_set_header X-Forwarded-For   $remote_addr;", share_block)


class Deployment3Tests(unittest.TestCase):
    def _run_deploy_s3_section(
        self,
        *,
        existing_secrets: set[str],
        extra_env: dict[str, str] | None = None,
    ) -> tuple[int, str, str, dict[str, str]]:
        """Execute the S3 secret provisioning block of deploy.sh against a stubbed docker CLI."""
        deploy_text = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        start = deploy_text.index('S3_ACCESS_SECRET="${DOCKETHALL_SECRET_PREFIX}s3_access_key"')
        end = deploy_text.index("# 3. Images")
        s3_snippet = deploy_text[start:end]

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = pathlib.Path(tmp) / "secrets"
            out_dir.mkdir()
            for name in existing_secrets:
                (out_dir / name).write_text("existing", encoding="utf-8")

            harness = (
                "set -euo pipefail\n"
                'DOCKETHALL_SECRET_PREFIX=""\n'
                "rand() { echo 'RandomKey1234567890123456789012'; }\n"
                "docker() {\n"
                '  if [ "$1" = "secret" ] && [ "$2" = "inspect" ]; then\n'
                f'    [ -f "{out_dir}/$3" ]\n'
                "    return $?\n"
                "  fi\n"
                '  if [ "$1" = "secret" ] && [ "$2" = "create" ]; then\n'
                f'    cat > "{out_dir}/$3"\n'
                "    return 0\n"
                "  fi\n"
                "  return 1\n"
                "}\n"
                "create_secret() {\n"
                '  if docker secret inspect "$1" >/dev/null 2>&1; then\n'
                '    echo "exists $1"\n'
                "  else\n"
                '    printf "%s" "$2" | docker secret create "$1" -\n'
                '    echo "created $1"\n'
                "  fi\n"
                "}\n"
                + s3_snippet
            )
            env = {k: v for k, v in os.environ.items() if k not in ("S3_ACCESS_KEY", "S3_SECRET_KEY")}
            if extra_env:
                env.update(extra_env)
            proc = subprocess.run(
                ["bash", "-c", harness],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            written = {p.name: p.read_text(encoding="utf-8") for p in out_dir.iterdir()}
            return proc.returncode, proc.stdout, proc.stderr, written

    def test_deploy_escapes_special_chars_in_s3_config_json(self) -> None:
        rc, _, stderr, written = self._run_deploy_s3_section(
            existing_secrets=set(),
            extra_env={
                "S3_ACCESS_KEY": 'ak"with\\quote',
                "S3_SECRET_KEY": 'sk"inject}],{"evil":true}',
            },
        )
        self.assertEqual(rc, 0, stderr)
        parsed = json.loads(written["seaweedfs_s3_config"])
        self.assertEqual(len(parsed["identities"]), 1)
        creds = parsed["identities"][0]["credentials"][0]
        self.assertEqual(creds["accessKey"], 'ak"with\\quote')
        self.assertEqual(creds["secretKey"], 'sk"inject}],{"evil":true}')

    def test_deploy_fails_closed_on_partial_s3_secret_state(self) -> None:
        rc, _, stderr, written = self._run_deploy_s3_section(
            existing_secrets={"s3_access_key", "s3_secret_key"},
        )
        self.assertNotEqual(rc, 0)
        self.assertIn("seaweedfs_s3_config is missing", stderr)
        self.assertNotIn("seaweedfs_s3_config", written)


def test_nginx_limits_the_size_of_stripe_webhooks():
    conf = read_nginx_config("web/nginx.conf")
    block = conf.split("location = /api/payments/webhook", 1)[1].split("}", 1)[0]
    assert "client_max_body_size 1m;" in block


def _stack(name: str) -> dict:
    return yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))


def test_only_the_web_server_can_be_reached_and_the_database_only_by_the_app():
    stack = _stack("docker-stack.yml")
    services = stack["services"]
    assert [name for name, service in services.items() if service.get("ports")] == ["web"]
    assert services["web"]["networks"] == ["frontend"]
    for name in ("db", "seaweedfs"):
        assert services[name]["networks"] == ["backend"], name
    for name, network in stack["networks"].items():
        assert network["driver_opts"]["encrypted"] == "true", name
        assert network["attachable"] is False, name
    assert _stack("docker-compose.demo.yml")["networks"]["backend"]["internal"] is True


def test_the_app_gets_its_passwords_as_secret_files():
    stack = _stack("docker-stack.yml")
    for name in ("api", "worker"):
        service = stack["services"][name]
        files = {re.search(r"/run/secrets/(\w+)", value).group(1) for key, value in service["environment"].items() if key.endswith("_FILE")}
        assert {"postgres_password", "session_secret", "secrets_encryption_key", "s3_secret_key"} <= files
        assert files <= set(service["secrets"]) <= set(stack["secrets"]), name
        assert not [key for key in service["environment"] if key.endswith(("PASSWORD", "SECRET", "_KEY"))], name


@pytest.mark.parametrize("name", ["web", "api", "worker"])
def test_our_containers_run_without_privileges(name):
    service = _stack("docker-stack.yml")["services"][name]
    assert service["cap_drop"] == ["ALL"]
    assert service["read_only"] is True
