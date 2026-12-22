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


"""What every answer tells browsers and shared caches, and which requests need proof of coming from this site."""

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.payments import ok, sql
from tests.support.platform import browser, operations
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401

# The only answers to a signed-in reader that a shared cache may keep: the same for everyone.
SHARED = {"/api/pdf/public/companions", "/api/public/share-card", "/api/branding/logo", "/api/branding/hero", "/api/agendas/preferences/logo"}


def test_answers_to_signed_in_people_are_private(api_app, admin_client, monkeypatch):
    from app import updates

    monkeypatch.setattr(updates, "_fetch_github_commits", lambda _repo: ([], ""))
    shared, guessed, seen = [], [], 0
    for op in operations(api_app, "GET"):
        res = op.send(admin_client)
        if res.headers.get("x-content-type-options") != "nosniff":
            guessed.append(op.path)
        seen += res.status_code == 200
        if "no-store" not in res.headers.get("cache-control", "") and op.path not in SHARED:
            shared.append((op.path, res.headers.get("cache-control")))
    assert (shared, guessed) == ([], [])
    assert seen > 100


@pytest.mark.parametrize("paper", ["packet", "minutes"])
def test_a_draft_agenda_is_private_and_a_published_one_is_shared(admin_client, anon_client, paper):
    agenda = make_agenda(admin_client, "Budget")["id"]
    draft = admin_client.get(f"/api/agendas/{agenda}/{paper}.pdf")
    assert draft.headers["cache-control"] == "private, no-store"
    finalize(admin_client, agenda)
    sql("UPDATE agendas SET minutes_status = 'approved' WHERE id = %s", agenda)
    published = anon_client.get(f"/api/agendas/public/{agenda}/{paper}.pdf")
    assert published.status_code == 200
    assert published.headers["cache-control"].startswith("public")
    assert published.headers["vary"] == "Host"
    assert draft.headers["x-content-type-options"] == published.headers["x-content-type-options"] == "nosniff"


def test_changes_by_a_signed_in_browser_must_come_from_this_site(api_app, admin_client):
    """Another site can make a browser send its cookie, but not a header of its own."""
    del admin_client.headers["X-Requested-With"]
    let_through = {
        op.path for op in operations(api_app, "POST", "PUT", "PATCH", "DELETE")
        if op.send(admin_client).json() != {"detail": "Missing Origin or CSRF header"}
    }
    assert let_through == {"/api/payments/webhook", "/api/utilities/mail-webhook"}  # checked by signature instead
    ok(admin_client.get("/api/me"))


def test_other_cookies_do_not_count_as_signed_in(anon_client):
    del anon_client.headers["X-Requested-With"]
    anon_client.cookies.set("session", "from-another-app")
    assert anon_client.post("/api/login", json={"username": "admin", "password": "wrong"}).status_code == 401


def test_only_the_server_itself_and_signed_in_people_see_whether_it_is_ready(anon_client, admin_client, applicant_client):
    outside = {"x-forwarded-for": "203.0.113.9"}
    assert "checks" in anon_client.get("/api/ready").json()
    assert anon_client.get("/api/ready", headers=outside).status_code == 401
    assert "checks" in admin_client.get("/api/ready", headers=outside).json()
    assert set(applicant_client.get("/api/ready", headers=outside).json()) == {"status"}


def test_readiness_is_not_told_to_a_direct_visitor_either(api_app, api_client):
    from fastapi.testclient import TestClient

    assert TestClient(api_app, client=("203.0.113.9", 1)).get("/api/ready").status_code == 401
    assert browser().get("/api/ready").status_code != 401
