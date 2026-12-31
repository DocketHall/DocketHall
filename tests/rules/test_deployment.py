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
import subprocess
import tempfile
import unittest
from pathlib import Path

from security_guard import read_nginx_config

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

    def test_docker_and_scripts_hardening(self):
        dockerfile = (ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
        self.assertNotIn("--forwarded-allow-ips=*", dockerfile)

        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertNotIn('COOKIE_SECURE: "${COOKIE_SECURE:-false}"', stack)
        self.assertNotIn("chrislusf/seaweedfs:latest", stack)
        self.assertIn("attachable: false", stack)
        self.assertIn("cap_drop: [ALL]", stack)
        self.assertIn("SESSION_SECRET_FILE:", stack)

        upgrade = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        self.assertIn('rm -rf -- "$REQUEST_FILE"', upgrade)
        self.assertIn("/var/log/dockethall", upgrade)
        self.assertIn("DOCKETHALL_VERIFY_GIT_SIG", upgrade)

        backup = (ROOT / "scripts" / "backup-offsite.sh").read_text(encoding="utf-8")
        self.assertIn("umask 077", backup)
        self.assertIn("chmod 700", backup)

        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("permissions:\n  contents: read", ci)

        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for pat in ("managed.env", "*.zip", "*.pem", "*.key", "*.bak"):
            self.assertIn(pat, gitignore)

    def test_docker_stack_network_segmentation_and_loopback_seaweedfs(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertIn("networks: [frontend]", stack)
        self.assertIn("networks: [frontend, backend]", stack)
        self.assertIn("networks: [backend]", stack)
        self.assertNotIn("networks: [dockethall]", stack)
        self.assertNotIn("-s3.ip.bind", stack)
        self.assertNotIn("-filer.ip.bind", stack)
        self.assertNotIn("-master.ip.bind", stack)
        self.assertNotIn("-volume.ip.bind", stack)
        self.assertIn("-s3.config=/run/secrets/seaweedfs_s3_config", stack)
        self.assertIn("-filer.exposeDirectoryData=false", stack)
        self.assertIn("10.240.0.0/24", stack)
        self.assertIn('TRUSTED_PROXIES: "${TRUSTED_PROXIES:-127.0.0.1,${FRONTEND_SUBNET:-10.240.0.0/24}}"', stack)
        self.assertNotIn("172.16.0.0/12", stack)
        self.assertNotIn("10.0.0.0/8", stack)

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

    def test_dockerfile_and_stack_use_forwarded_allow_ips_env(self) -> None:
        dockerfile = (ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("ENV FORWARDED_ALLOW_IPS=", dockerfile)
        self.assertNotIn("--forwarded-allow-ips=", dockerfile)

        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertIn("FORWARDED_ALLOW_IPS:", stack)

    def test_demo_compose_pins_postgres_and_segments_networks(self) -> None:
        demo = (ROOT / "docker-compose.demo.yml").read_text(encoding="utf-8")
        self.assertIn("postgres:16-alpine@sha256:", demo)
        self.assertNotIn("--forwarded-allow-ips=", demo)
        self.assertIn("FORWARDED_ALLOW_IPS:", demo)
        self.assertIn("networks:\n  frontend:\n  backend:\n    internal: true", demo)

    def test_scripts_pass_bash_syntax(self) -> None:
        for rel in ("scripts/upgrade.sh", "scripts/install-vps.sh", "scripts/deploy.sh", "scripts/backup-offsite.sh"):
            proc = subprocess.run(["bash", "-n", str(ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"{rel} syntax error: {proc.stderr}")

    def test_upgrade_and_deploy_pin_commit_sha_and_support_cosign(self) -> None:
        upgrade = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        install = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")

        self.assertIn('DOCKETHALL_UPGRADE_COMMIT="$FULL_COMMIT"', upgrade)
        self.assertIn('normalize_sha_tag "$DOCKETHALL_UPGRADE_COMMIT"', deploy)
        self.assertIn('echo "sha-${raw}"', deploy)
        self.assertIn("DOCKETHALL_VERIFY_IMAGE_SIG", deploy)
        self.assertIn("verify_image ", deploy)
        self.assertNotIn('DOCKETHALL_TAG "${DOCKETHALL_TAG:-latest}"', install)

    def test_deploy_removes_unpinned_node20_root_fallback(self) -> None:
        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertNotIn("node:20-alpine", deploy)

    def test_backup_offsite_uses_swarm_service_labels_and_removes_plaintext_after_gpg(self) -> None:
        backup = (ROOT / "scripts" / "backup-offsite.sh").read_text(encoding="utf-8")
        self.assertIn('label=com.docker.swarm.service.name=${STACK_NAME}_db', backup)
        self.assertIn('label=com.docker.swarm.service.name=${STACK_NAME}_api', backup)
        self.assertIn('label=com.docker.swarm.service.name=${STACK_NAME}_seaweedfs', backup)
        self.assertNotIn('--filter "name=${STACK_NAME}_db"', backup)
        self.assertIn('test -s "${DEST}/backup.tar.gpg"', backup)
        self.assertIn('rm -f "${DEST}/postgres.dump" "${DEST}/storage_data.tar.gz" "${DEST}/SHA256SUMS"', backup)

    def test_health_check_and_demo_reset_pass_bash_syntax(self) -> None:
        for rel in ("scripts/health-check.sh", "scripts/demo-reset.sh"):
            proc = subprocess.run(["bash", "-n", str(ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"{rel} syntax error: {proc.stderr}")

    def test_cloud_init_runs_bash_euo_pipefail_with_trap_and_chained_sha256(self) -> None:
        cloud_init = (ROOT / "scripts" / "cloud-init.yaml").read_text(encoding="utf-8")
        self.assertIn("- bash", cloud_init)
        self.assertIn("- -euo", cloud_init)
        self.assertIn("- pipefail", cloud_init)
        self.assertIn("trap 'rm -f \"${TMP_INSTALL:-}\"' EXIT", cloud_init)
        self.assertIn('sha256sum -c - && bash "$TMP_INSTALL"', cloud_init)

    def test_health_check_uses_exact_stack_namespace_and_service_name(self) -> None:
        health = (ROOT / "scripts" / "health-check.sh").read_text(encoding="utf-8")
        self.assertIn("label=com.docker.stack.namespace=${STACK_NAME}", health)
        self.assertIn("'$1==s && !found++ {print $2}'", health)
        self.assertNotIn('--filter "name=${STACK_NAME}_${svc}"', health)

    def test_demo_reset_deletes_dotfiles_with_find(self) -> None:
        demo_reset = (ROOT / "scripts" / "demo-reset.sh").read_text(encoding="utf-8")
        self.assertIn("find /data/records -mindepth 1 -delete", demo_reset)
        self.assertNotIn("rm -rf /data/records/*", demo_reset)

    def test_release_and_ci_workflows_hardened(self) -> None:
        rel = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

        self.assertIn("concurrency:", rel)
        self.assertIn("persist-credentials: false", rel)
        self.assertIn("pip install --require-hashes -r api/requirements-dev.txt", rel)
        self.assertIn("verify:\n", rel)
        self.assertIn("needs: verify", rel)
        self.assertNotIn("npm install -g npm@latest", rel)
        self.assertNotIn("npm install -g npm@latest", ci)
        self.assertIn("persist-credentials: false", ci)

    def test_swarm_overlay_subnet_and_nginx_docs(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertIn("subnet: ${FRONTEND_SUBNET:-10.240.0.0/24}", stack)
        self.assertIn("TRUSTED_PROXIES: \"${TRUSTED_PROXIES:-127.0.0.1,${FRONTEND_SUBNET:-10.240.0.0/24}}\"", stack)
        self.assertIn("secrets_encryption_key", stack)

        nginx = read_nginx_config("web/nginx.conf")
        self.assertIn("set_real_ip_from <LB_IP_OR_CIDR>", nginx)

    def test_supply_chain_alignment_and_gpg_passphrase_file(self) -> None:
        install = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertIn("python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d", install)
        self.assertNotIn("python:3.13-slim@", install)

        backup = (ROOT / "scripts" / "backup-offsite.sh").read_text(encoding="utf-8")
        self.assertIn("BACKUP_GPG_PASSPHRASE_FILE", backup)

    def test_docker_stack_wires_secrets_encryption_key(self):
        src = _read("docker-stack.yml")
        self.assertIn("SECRETS_ENCRYPTION_KEY_FILE:", src)
        self.assertIn("/run/secrets/secrets_encryption_key", src)
        self.assertIn("- secrets_encryption_key", src)
        self.assertIn("name: ${DOCKETHALL_SECRET_PREFIX:-}secrets_encryption_key", src)

    def test_nginx_rate_limits_cover_public_payment_checkout_and_verify(self):
        src = _read("web/nginx_rate_limits.conf")
        self.assertIn("payments/checkout", src)
        self.assertIn("payments/verify-session", src)

    def test_deployment_scripts_hardening(self):
        snap_src = _read("scripts/demo-snapshot.sh")
        self.assertIn("umask 077", snap_src)
        self.assertIn('chmod 700 "$SNAP_DIR"', snap_src)

        vps_src = _read("scripts/install-vps.sh")
        self.assertIn('chmod 700 "$UPGRADE_DIR"', vps_src)
        self.assertNotIn('chmod 755 "$UPGRADE_DIR"', vps_src)

        deploy_src = _read("scripts/deploy.sh")
        self.assertIn("^[a-z0-9][a-z0-9-]{0,31}$", deploy_src)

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

    def test_swarm_and_deploy_provision_random_admin_initial_password(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertIn("ADMIN_INITIAL_PASSWORD_FILE: /run/secrets/admin_initial_password", stack)
        self.assertIn("admin_initial_password:", stack)

        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertIn("admin_initial_password", deploy)
        self.assertIn("initial 'admin' password", deploy)

    def test_vps_installer_enforces_swarm_port_firewall_and_gpg_keyring(self) -> None:
        install = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertIn("dockethall-firewall.service", install)
        self.assertIn("DOCKER-USER", install)
        self.assertIn("WARNING: DOMAIN is not set", install)
        self.assertIn("/etc/dockethall/gnupg", install)
        self.assertIn("DOCKETHALL_VERIFY_GIT_SIG", install)

        upgrade = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        self.assertIn("use_installed_release_key", upgrade)
        release_tag = (ROOT / "scripts" / "release-tag.sh").read_text(encoding="utf-8")
        self.assertIn("${RELEASE_GNUPGHOME:-/etc/dockethall/gnupg}", release_tag)

    def test_seaweedfs_requires_s3_auth_and_loopback_filer(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertIn("chrislusf/seaweedfs:3.79", stack)
        self.assertIn("S3_ACCESS_KEY_FILE: /run/secrets/s3_access_key", stack)
        self.assertIn("S3_SECRET_KEY_FILE: /run/secrets/s3_secret_key", stack)
        self.assertIn("-s3.config=/run/secrets/seaweedfs_s3_config", stack)
        self.assertIn("-filer.exposeDirectoryData=false", stack)
        self.assertIn("seaweedfs_s3_config:", stack)

        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertIn("s3_access_key", deploy)
        self.assertIn("s3_secret_key", deploy)
        self.assertIn("seaweedfs_s3_config", deploy)

    def test_installer_and_deploy_script_hardening(self) -> None:
        installer = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertIn("^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$", installer)
        self.assertIn("write_env_file()", installer)
        self.assertIn("umask 077", installer)
        self.assertIn("install -m 600 /dev/null", installer)
        self.assertIn("printf '%s=%q\\n'", installer)
        self.assertIn("write_env_file /etc/dockethall/upgrade.env", installer)
        self.assertIn("write_env_file /etc/dockethall/backup.env", installer)

        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertNotIn("echo \"    initial 'admin' password (save this): ${GENERATED_ADMIN_PW}\"", deploy)
        self.assertIn("install -m 600 /dev/null \"$ADMIN_PW_OUT\"", deploy)

    def test_deploy_script_uses_safe_json_and_guards_partial_s3_secrets(self) -> None:
        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertNotIn('printf \'{"identities":[', deploy)
        self.assertIn("json.dumps(", deploy)
        self.assertIn("HAS_S3_ACCESS", deploy)
        self.assertIn("HAS_S3_SECRET", deploy)
        self.assertIn("HAS_S3_CONFIG", deploy)
        self.assertIn("already exist, but ${S3_CONFIG_SECRET} is missing", deploy)

    def test_api_dockerfile_narrows_forwarded_allow_ips(self) -> None:
        dockerfile = (ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn('ENV FORWARDED_ALLOW_IPS="127.0.0.1,172.16.0.0/12"', dockerfile)
        self.assertNotIn("--forwarded-allow-ips=", dockerfile)
        self.assertNotIn("10.0.0.0/8", dockerfile)
        self.assertNotIn("192.168.0.0/16", dockerfile)

    def test_docker_stack_encrypts_swarm_overlay_network(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        for net_name in ("frontend", "backend"):
            net_idx = stack.index(f"  {net_name}:\n")
            net_block = stack[net_idx : net_idx + 180]
            self.assertIn("driver: overlay", net_block)
            self.assertIn("driver_opts:", net_block)
            self.assertIn('encrypted: "true"', net_block)

    def test_workflows_avoid_shell_interpolation_and_pin_trivy_and_sast(self):
        release_yml = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        ci_yml = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

        self.assertNotIn("${{ github.ref }}", release_yml)
        self.assertNotIn("${{ github.repository_owner }}", release_yml)
        self.assertIn("$GITHUB_REPOSITORY_OWNER", release_yml)
        self.assertIn("$GITHUB_REF", release_yml)
        self.assertIn("python scripts/security_guard.py", release_yml)
        self.assertIn("pip-audit -r api/requirements.txt", release_yml)
        self.assertIn("npm audit --audit-level=high", release_yml)

        pinned_trivy = "aquasec/trivy:0.58.2@sha256:"
        self.assertIn(pinned_trivy, release_yml)
        self.assertIn(pinned_trivy, ci_yml)

    def test_provisioning_and_demo_scripts_hardened(self):
        cloud_init = (ROOT / "scripts" / "cloud-init.yaml").read_text(encoding="utf-8")
        self.assertIn("^[0-9a-f]{40}$", cloud_init)
        self.assertIn('if [ -z "${INSTALL_SHA256:-}" ]; then', cloud_init)
        self.assertIn("--proto '=https' --tlsv1.2", cloud_init)

        for rel in ("scripts/demo-reset.sh", "scripts/upgrade-demo.sh"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("verified_release_ref main HEAD", src, f"{rel} must verify git signatures")

        install_vps = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertIn("^/[A-Za-z0-9._/-]+$", install_vps)
        self.assertIn('"$DOCKETHALL_PORT" -lt 1024', install_vps)
        self.assertIn("--proto '=https' --tlsv1.2", install_vps)
        self.assertIn('DOCKETHALL_PULL_ONLY:-true', install_vps)
        self.assertNotIn(":${DOCKETHALL_PORT}", install_vps.splitlines()[-2])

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

    def test_nginx_rate_limits_password_reset_confirm(self):
        """Both nginx.conf and nginx.demo.conf must rate-limit /api/password-reset/confirm."""
        prod_conf = self._read("web/nginx.conf")
        self.assertIn("password-reset/confirm", prod_conf)
        demo_conf = self._read("web/nginx.demo.conf")
        self.assertIn("password-reset/confirm", demo_conf)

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

    def test_deploy_script_bash_syntax(self) -> None:
        proc = subprocess.run(
            ["bash", "-n", str(ROOT / "scripts" / "deploy.sh")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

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
