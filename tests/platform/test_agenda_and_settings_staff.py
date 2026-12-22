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

"""Turning parts of the site on and off is for administrators, and each change is in the audit log."""
"""Agendas and the city's settings are two permissions: neither one gives the other."""

import pytest

from tests.support.agendas import make_agenda
from tests.support.payments import ok
from tests.support.platform import picture, sign_up

BRANDING = [
    ("PUT", "/api/branding", {"json": {"city_title": "Changed"}}),
    ("PUT", "/api/agendas/preferences/general", {"json": {"city_title": "Changed"}}),
    *((method, f"{base}/{kind}", {"files": {"file": ("a.png", picture(), "image/png")}} if method == "POST" else {})
      for base, kind in (("/api/branding", "logo"), ("/api/branding", "hero"), ("/api/agendas/preferences", "logo")) for method in ("POST", "DELETE")),
]


@pytest.mark.parametrize(("method", "path", "sent"), BRANDING)
def test_only_settings_staff_change_the_citys_branding(admin_client, method, path, sent):
    if method == "DELETE":
        ok(admin_client.post(path, files={"file": ("a.png", picture(), "image/png")}))
    before = ok(admin_client.get("/api/branding"))
    assert sign_up("non_admin_staff", "agendas.manage").request(method, path, **sent).status_code == 403
    assert ok(admin_client.get("/api/branding")) == before
    ok(sign_up("non_admin_staff", "settings.manage").request(method, path, **sent))
    assert ok(admin_client.get("/api/branding")) != before


@pytest.mark.parametrize(("permission", "answer"), [("agendas.manage", 403), ("settings.manage", 200), ("pages.manage", 200), ("blog.manage", 200)])
def test_home_page_text_belongs_to_settings_and_website_staff(api_client, permission, answer):
    assert sign_up("non_admin_staff", permission).put("/api/branding/home-text", json={"home_heading": "Hello"}).status_code == answer


def test_only_settings_staff_see_the_launch_checklist(api_client):
    assert sign_up("non_admin_staff", "agendas.manage").get("/api/backup/readiness").status_code == 403
    ok(sign_up("non_admin_staff", "settings.manage").get("/api/backup/readiness"))


def test_only_agenda_staff_work_on_agendas(admin_client):
    agenda = make_agenda(admin_client, "Repair the bridge")
    url = f"/api/agendas/{agenda['id']}"
    saved = ok(admin_client.get("/api/agendas/preferences"))
    requests = [
        ("GET", "/api/agendas/preferences", None), ("PUT", "/api/agendas/preferences", saved),
        ("GET", "/api/agendas/backlog", None), ("POST", "/api/agendas/backlog", {"title": "Later"}),
        ("POST", "/api/agendas", {"title": "New", "body": "City Council", "meeting_date": "2027-04-01"}),
        ("PATCH", url, {"title": "Changed"}), ("POST", f"{url}/items", {"title": "Added"}), ("DELETE", url, None),
    ]
    settings, agendas = sign_up("non_admin_staff", "settings.manage"), sign_up("non_admin_staff", "agendas.manage")
    for method, path, body in requests:
        assert settings.request(method, path, json=body).status_code == 403, (method, path)
    assert ok(admin_client.get(url))["title"] == agenda["title"]
    for method, path, body in requests:
        assert agendas.request(method, path, json=body).status_code in (200, 201), (method, path)
