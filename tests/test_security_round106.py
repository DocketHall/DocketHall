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

"""Regression tests for Round 106 Dockerfile, demo compose, and demo nginx hardening."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class Round106InfraAndDemoNginxTests(unittest.TestCase):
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

    def test_demo_nginx_scopes_sub_filter_and_hardens_headers(self) -> None:
        conf = (ROOT / "web" / "nginx.demo.conf").read_text(encoding="utf-8")
        self.assertIn("server_tokens off;", conf)
        self.assertNotIn("172.16.0.0/12", conf)
        self.assertNotIn("10.0.0.0/8", conf)

        # sub_filter must not appear before the public location blocks (server-level)
        public_idx = conf.index("location = / {")
        self.assertNotIn("sub_filter", conf[:public_idx])

        # sub_filter must not appear in /app or /api/ blocks
        app_idx = conf.index("location ~ ^/app(/.*)?$ {")
        self.assertNotIn("sub_filter", conf[app_idx:])

        auth_idx = conf.index("location = /_auth {")
        auth_block = conf[auth_idx : auth_idx + 400]
        self.assertIn("proxy_set_header X-Real-IP         $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-For   $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_proto;", auth_block)


if __name__ == "__main__":
    unittest.main()
