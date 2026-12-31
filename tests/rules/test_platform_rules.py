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


"""Rules about source and deployment files that no request can show."""

import ast
import importlib.util
import re

import pytest
import yaml
from security_guard import read_nginx_config

from tests.support.paths import REPO

APP = REPO / "api" / "app"
WEB = ("nginx.conf", "nginx.demo.conf")

PUBLIC_PATHS = (
    "/api/agendas/public/1/comments", "/api/agendas/public/1/speakers", "/api/calendar/programs/1/register",
    "/api/gallery/public/photos/1/like", "/api/ai/public/command/stream",
    "/api/permits/public/lookup", "/api/permits/public/verify", "/api/public/search", "/api/public/transparency", "/api/public/performance",
    "/api/utilities/accounts/apply", "/api/complaints/documents/1/download", "/api/records/requests/public-download/abc",
)


def _calls():
    for path in sorted(APP.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", None) or getattr(node.func, "id", "")
                yield f"{path.relative_to(APP)}:{node.lineno}", name, node


def _nginx(name):
    return read_nginx_config(f"web/{name}")


def _block(conf, start):
    return conf.split(start, 1)[1].split("}", 1)[0]


def _compose(name):
    return yaml.safe_load((REPO / name).read_text(encoding="utf-8"))["services"]


def test_files_and_answers_are_read_with_a_size_limit():
    unlimited = [where for where, name, call in _calls() if name == "read" and not call.args and not call.keywords]
    small_local_files = {"db/__init__.py", "env.py"}
    assert [w for w in unlimited if w.split(":")[0] not in small_local_files | {"storage/s3.py"}] == []


def test_links_in_messages_never_use_an_address_the_visitor_chose():
    """These send a visitor's own browser somewhere, or write a page that it asked for. None of them writes an email."""
    asked = {where.split(":")[0] for where, name, _ in _calls() if name == "get_app_base_url"}
    assert asked == {
        "sign_in/sso.py", "search/__init__.py", "payments/stripe_routes.py", "modules/codification/code_pdfs.py",
        "modules/communications/blog/public.py",
    }


def test_the_request_path_never_comes_from_the_host_header():
    """``request.url`` is put together from the Host header, so a malformed one can change its path."""
    from_url = [
        f"{path.relative_to(APP)}:{node.lineno}"
        for path in sorted(APP.rglob("*.py")) for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Attribute) and node.attr == "path"
        and isinstance(node.value, ast.Attribute) and node.value.attr == "url"
    ]
    assert from_url == [], 'use request.scope["path"]'


def test_names_imported_inside_functions_exist():
    """These imports run only when the function does, so a wrong name would first be noticed by a visitor."""
    missing = []
    for path in sorted(APP.rglob("*.py")):
        package = ("app", *path.relative_to(APP).parent.parts)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level:
                module = ".".join((*package[: len(package) - node.level + 1], *filter(None, [node.module])))
                found = importlib.import_module(module)
                missing += [f"{path.relative_to(APP)}:{node.lineno} {module}.{a.name}" for a in node.names
                            if a.name != "*" and not hasattr(found, a.name)
                            and not (hasattr(found, "__path__") and importlib.util.find_spec(f"{module}.{a.name}"))]
    assert missing == []


def test_every_audit_entry_says_what_happened():
    silent = [where for where, name, call in _calls() if name in ("record_audit", "record_event")
              and len(call.args) < 5 and not any(k.arg in ("summary", None) for k in call.keywords)]
    assert silent == []


def test_a_change_is_recorded_where_it_is_made():
    """``record_event`` saves its entry apart from any change. It is only for what these files do: files that are downloaded,
    messages and letters that are sent, sign-ins and requests that keep nothing here, and work saved in many steps.
    """
    assert {where.split(":")[0] for where, name, _ in _calls() if name == "record_event"} == {
        "ai_assistant/confirmations.py", "ai_assistant/conversation.py", "backup/archive.py", "backup/offsite.py", "answers/csv_utils.py",
        "modules/codification/bulk_actions.py", "modules/codification/bulk_workers.py", "modules/communications/forms/routes.py",
        "modules/permits/reports/operational.py", "modules/permits/renewals/reminder_routes.py", "modules/utilities/mailing.py",
        "sign_in/session_routes.py", "sla.py", "registry/tool_helpers.py", "setup/updates.py", "messages/webhooks.py",
    }


@pytest.mark.parametrize("name", WEB)
@pytest.mark.parametrize("path", PUBLIC_PATHS)
def test_the_web_server_limits_how_often_public_pages_are_asked_for(name, path):
    """As nginx does: an exact location first, then the first expression that matches."""
    conf = _nginx(name)
    blocks = re.findall(r"^\s*location (=|~) (\S+) \{(.*?)^\s*\}", conf, re.S | re.M)
    exact = [body for kind, where, body in blocks if kind == "=" and where == path]
    matching = [body for kind, where, body in blocks if kind == "~" and re.search(where, path)]
    assert "limit_req zone=" in (exact + matching + [""])[0]


@pytest.mark.parametrize("name", WEB)
def test_staff_program_files_are_served_only_after_signing_in(name):
    assert "auth_request /_auth;" in _block(_nginx(name), "location ^~ /assets/app/ {")
    assert "'assets/app/[name]-[hash].js'" in (REPO / "web" / "vite.config.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", WEB)
def test_the_sign_in_check_asks_the_right_city(name):
    check = _block(_nginx(name), "location = /_auth {")
    assert re.search(r"proxy_set_header Host\s+\$api_host;", check)
    assert re.search(r'proxy_set_header X-Tenant-Slug\s+"";', check)


def test_the_demo_sends_the_same_protections_to_browsers():
    headers = (REPO / "web" / "security_headers.demo.conf").read_text(encoding="utf-8")
    for part in ("Strict-Transport-Security $hsts_header", "object-src 'none'", "base-uri 'self'", "form-action 'self'"):
        assert part in headers


def test_servers_keep_only_the_rights_they_need():
    stack = _compose("docker-stack.yml")
    assert "NET_BIND_SERVICE" not in str(stack)
    assert {tuple(s["cap_add"]) for s in stack.values() if "cap_add" in s} == {("CHOWN", "DAC_OVERRIDE", "FOWNER", "SETUID", "SETGID")}
    demo = _compose("docker-compose.demo.yml")
    assert all(s["cap_drop"] == ["ALL"] and "no-new-privileges:true" in s["security_opt"] for s in demo.values())
    assert [name for name, s in demo.items() if not s.get("read_only")] == ["db"]


def test_the_web_server_listens_on_a_port_that_needs_no_special_rights():
    assert [p["target"] for p in _compose("docker-stack.yml")["web"]["ports"]] == [8080]


@pytest.mark.parametrize("name", ["PLATFORM_ADMIN_TOKEN", "SESSION_SECRET", "SMTP_PASSWORD", "GEMINI_API_KEY", "PLATFORM_SUPPORT_PASSWORD"])
def test_secrets_reach_the_app_as_files(name):
    settings = _compose("docker-stack.yml")["api"]["environment"]
    assert "/run/secrets/" in settings[f"{name}_FILE"]
    assert name not in settings


def test_the_worker_runs_with_the_settings_of_the_api():
    services = _compose("docker-stack.yml")
    api, worker = services["api"], services["worker"]
    assert worker["image"] == api["image"]
    assert worker["secrets"] == api["secrets"]
    assert {k: v for k, v in worker["environment"].items() if k != "DB_POOL_MAX_SIZE"} == api["environment"]
    assert "records_data:/data/records" in worker["volumes"]
    assert worker["deploy"]["replicas"] == "${WORKER_REPLICAS:-0}"


def test_updates_are_accepted_only_when_signed_unless_the_city_says_otherwise():
    assert 'if [ "${DOCKETHALL_VERIFY_GIT_SIG:-true}" = "true" ]' in (REPO / "scripts" / "upgrade.sh").read_text(encoding="utf-8")


def test_the_file_store_is_installed_at_a_fixed_version():
    script = (REPO / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
    assert re.findall(r"chrislusf/seaweedfs:(\S+?)@sha256:[0-9a-f]{64}", script) == ["3.79"]
    assert script.count("chrislusf/seaweedfs") == 1


def test_package_downloads_work_behind_simple_proxies():
    """Some proxies mix up several requests sent at once, which breaks building the image."""
    commands = re.findall(r"apt-get [^&\n]*", (REPO / "api" / "Dockerfile").read_text(encoding="utf-8"))
    assert commands
    assert all("Acquire::http::Pipeline-Depth=0" in c for c in commands if " clean" not in c)
