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

"""Rules for the nginx settings that no request to the API could show."""

import unittest

from security_guard import NGINX_CONFIGS, read_nginx_config

from tests.support.paths import REPO as ROOT


class NginxTests(unittest.TestCase):
    def test_nginx_configs_rate_limit_change_password_and_public_record_downloads(self) -> None:
        for rel in NGINX_CONFIGS:
            cfg = read_nginx_config(rel)
            self.assertIn("change-password", cfg, f"{rel} missing /api/change-password rate limit")
            self.assertIn(
                "records/public/files/[0-9]+/download",
                cfg,
                f"{rel} missing public record file download rate limit",
            )

    def test_demo_nginx_scopes_sub_filter_and_hardens_headers(self) -> None:
        conf = read_nginx_config("web/nginx.demo.conf")
        self.assertIn("server_tokens off;", conf)
        self.assertIn("sub_filter", conf)
        self.assertNotIn("172.16.0.0/12", conf)
        self.assertNotIn("10.0.0.0/8", conf)

        # sub_filter must not appear before the public location blocks (server-level)
        public_idx = conf.index("location = / {")
        self.assertNotIn("sub_filter", conf[:public_idx])

        # sub_filter must not appear in /app or /api/ blocks
        app_idx = conf.index("location ~ ^/app(/.*)?$ {")
        self.assertNotIn("sub_filter", conf[app_idx:])

        auth_idx = conf.index("location = /_auth {")
        auth_block = conf[auth_idx : auth_idx + 450]
        self.assertIn("proxy_set_header X-Real-IP         $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-For   $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_proto;", auth_block)

    def test_nginx_production_and_demo_pdf_and_sse_parity(self) -> None:
        prod = read_nginx_config("web/nginx.conf")
        demo = read_nginx_config("web/nginx.demo.conf")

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

    def test_only_the_demo_adds_analytics_to_pages(self) -> None:
        self.assertNotIn("sub_filter", read_nginx_config("web/nginx.conf"))

    def test_every_included_file_reaches_both_containers(self) -> None:
        dockerfile = (ROOT / "web" / "Dockerfile").read_text(encoding="utf-8")
        demo_compose = (ROOT / "docker-compose.demo.yml").read_text(encoding="utf-8")
        for name in ("nginx_http_common.conf", "nginx_server_common.conf", "nginx_rate_limits.conf"):
            self.assertIn(f"COPY {name} /etc/nginx/{name}", dockerfile)
            self.assertIn(f"./web/{name}:/etc/nginx/{name}:ro", demo_compose)
        self.assertIn("./web/demo_page_extras.conf:/etc/nginx/page_extras.conf:ro", demo_compose)
