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


"""Mail about reviewing a permit goes to staff, never to a resident named on a step or watcher list."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import catch_mail, sign_up

ROLES = [("admin_staff", True), ("applicant", False), ("read_only", False)]
people = pytest.mark.parametrize(("role", "is_staff"), ROLES)


def step(client, permit, **body):
    return ok(client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Plan check", **body}), 201)


def last_step(permit):
    return sql("SELECT id FROM permit_workflow_steps WHERE permit_id = %s ORDER BY id DESC", permit["id"])[0]


def was_mailed(mail, person):
    return any(person.user["email"] in to for to, _, _ in mail)


@people
def test_watchers(admin_client, applicant_client, api_app, monkeypatch, role, is_staff):
    permit = make_permit(admin_client, applicant_client)
    person = sign_up(api_app, role)
    url = f"/api/permits/{permit['id']}"
    ok(admin_client.put(f"{url}/watchers", json={"user_ids": [person.user["id"]]}))
    assert sql("SELECT count(*) FROM permit_watchers WHERE permit_id = %s", permit["id"]) == (int(is_staff),)
    # Someone who lost their staff role may still be on the list.
    sql("INSERT INTO permit_watchers (permit_id, user_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", permit["id"], person.user["id"])
    mail = catch_mail(monkeypatch)
    step(admin_client, permit)
    assert was_mailed(mail, person) == is_staff


@people
def test_sending_for_review(admin_client, applicant_client, api_app, monkeypatch, role, is_staff):
    permit = make_permit(admin_client, applicant_client)
    person = sign_up(api_app, role)
    mail = catch_mail(monkeypatch)
    res = admin_client.post(f"/api/permits/{permit['id']}/send-for-review", json={"user_ids": [person.user["id"]]})
    assert res.status_code == (200 if is_staff else 404)
    assert was_mailed(mail, person) == is_staff


@people
@pytest.mark.parametrize("how", ["added in progress", "started", "next in line"])
def test_steps(admin_client, applicant_client, api_app, monkeypatch, role, is_staff, how):
    permit = make_permit(admin_client, applicant_client)
    person = sign_up(api_app, role)
    name = person.user["username"]
    url = f"/api/permits/{permit['id']}/workflow"
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])
    mail = catch_mail(monkeypatch)
    if how == "added in progress":
        step(admin_client, permit, assigned_to=name, status="in_progress")
    elif how == "started":
        step(admin_client, permit, assigned_to=name)
        ok(admin_client.patch(f"{url}/{last_step(permit)}", json={"status": "in_progress"}))
    else:
        step(admin_client, permit)
        first = last_step(permit)
        step(admin_client, permit, assigned_to=name)
        ok(admin_client.patch(f"{url}/{first}", json={"status": "approved"}))
    assert was_mailed(mail, person) == is_staff
