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

import json
import re
import unittest

import pytest
import yaml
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
        self.assertIn("agendas/public/[0-9]+/(packet|packet-print|minutes)\\.pdf", prod)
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


def _map(conf: str, variable: str) -> list[tuple[str, str]]:
    body = re.search(rf"^map \S+ \${variable} \{{\n(.*?)^\}}", conf, re.S | re.M)[1]
    return re.findall(r'^\s*"?(.*?)"?\s+(\S+);$', body, re.M)


def _look_up(conf: str, variable: str, value: str) -> str:
    """The value nginx's `map` gives: the first expression that matches, else the default."""
    rules = _map(conf, variable)
    for pattern, result in rules:
        if pattern.startswith("~"):
            found = re.search(pattern[1:].replace("(?<", "(?P<"), value)
            if found:
                return found.groupdict().get(result.lstrip("$"), value)
        elif pattern == value:
            return result.strip('"')
    return dict(rules)["default"]


@pytest.mark.parametrize("host", ("localhost:8080", "permits.example.gov", "City.Example.gov:443", "10.0.0.5", "[::1]:8080"))
def test_the_api_is_given_the_address_the_visitor_used(host):
    assert _look_up(read_nginx_config("web/nginx.conf"), "api_host", host) == host


@pytest.mark.parametrize("host", ("city.gov?x", "city.gov/x", "city.gov#x", "me@city.gov", "a,b", "city.gov:80:90", "city gov"))
@pytest.mark.parametrize("name", NGINX_CONFIGS)
def test_a_malformed_address_never_reaches_the_api(name, host):
    conf = read_nginx_config(name)
    assert _look_up(conf, "api_host", host) == "invalid"
    assert re.search(r"if \(\$api_host = invalid\) \{\s*return 400;", conf)
    assert set(re.findall(r"proxy_set_header Host\s+(\S+);", conf)) == {"$api_host"}


@pytest.mark.parametrize("name", NGINX_CONFIGS)
def test_the_access_log_leaves_out_codes_in_addresses(name):
    conf = read_nginx_config(name)
    assert re.findall(r"access_log ([^;]+);", conf) == ["/var/log/nginx/access.log without_query"]
    fields = set(re.findall(r"\$\w+", re.search(r"log_format without_query (.*?);\n", conf, re.S)[1]))
    assert not fields & {"$request", "$request_uri", "$args", "$query_string", "$http_referer"}
    assert _look_up(conf, "logged_uri", "/api/subscriptions/confirm?token=abc") == "/api/subscriptions/confirm"
    assert _look_up(conf, "logged_referer", "https://city.gov/?reset=abc") == "https://city.gov/"


def test_only_the_demos_public_pages_may_run_analytics():
    conf = read_nginx_config("web/nginx.demo.conf")
    blocks = re.findall(r"^    location ([^\n]*) \{(.*?)^    \}", conf, re.S | re.M)
    relaxed = [where for where, body in blocks if "page_headers.conf" in body]
    assert relaxed == [where for where, body in blocks if "sub_filter" in body]
    assert not [where for where in relaxed if "app" in where]
    assert "security_headers.conf;" in dict(blocks)["~ ^/app(/.*)?$"]

    mounts = yaml.safe_load((ROOT / "docker-compose.demo.yml").read_text(encoding="utf-8"))["services"]["web"]["volumes"]
    assert "./web/security_headers.demo.conf:/etc/nginx/page_headers.conf:ro" in mounts
    assert not [m for m in mounts if ":/etc/nginx/security_headers.conf" in m]
    assert "googletagmanager" not in (ROOT / "web" / "security_headers.conf").read_text(encoding="utf-8")
    dockerfile = (ROOT / "web" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY security_headers.conf /etc/nginx/page_headers.conf" in dockerfile


def test_temporary_files_fit_in_the_web_servers_memory():
    mib = 1024 * 1024
    stack = yaml.safe_load((ROOT / "docker-stack.yml").read_text(encoding="utf-8"))["services"]["web"]
    sizes = [v["tmpfs"]["size"] for v in stack["volumes"] if v["type"] == "tmpfs"]
    assert stack["deploy"]["resources"]["limits"]["memory"] == "256M"
    assert sum(sizes) <= 128 * mib

    demo = yaml.safe_load((ROOT / "docker-compose.demo.yml").read_text(encoding="utf-8"))["services"]["web"]
    sizes = [int(re.search(r":size=(\d+)m$", mount)[1]) for mount in demo["tmpfs"]]
    assert demo["deploy"]["resources"]["limits"]["memory"] == "128M"
    assert sum(sizes) <= 64


@pytest.mark.parametrize("name", NGINX_CONFIGS)
def test_one_address_can_keep_only_so_many_requests_open(name):
    """A location with a connection limit of its own does not take over the server's, so each repeats it."""
    conf = read_nginx_config(name)
    blocks = [body for body in re.findall(r"^\s*location [^\n]*\{(.*?)^\s*\}", conf, re.S | re.M) if "limit_conn " in body]
    server = re.sub(r"^    location .*?^    \}|^location .*?^\}", "", conf, flags=re.S | re.M)
    assert blocks
    for body in (*blocks, server):
        assert "limit_conn open_conn 200;" in body, body


@pytest.mark.parametrize("name", NGINX_CONFIGS)
def test_a_file_above_the_limit_gets_an_answer_in_the_form_of_the_api(name):
    """Else the person sees nginx's own page, or a message without a reason."""
    conf = read_nginx_config(name)
    assert conf.count("error_page 413 = @too_large;") == 1
    answer = re.search(r"location @too_large \{\s*default_type application/json;\s*return 413 '(.*?)';", conf)[1]
    assert json.loads(answer) == {"detail": "The file is too large."}
    # A location with an error_page of its own takes none from the server, so none of those may take uploads.
    for block in re.findall(r"^    location [^\n]*\{\n.*?^    \}", conf, re.S | re.M):
        assert "error_page" not in block or "client_max_body_size" not in block, block
