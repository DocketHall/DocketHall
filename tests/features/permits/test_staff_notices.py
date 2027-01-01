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
from tests.support.permits import catch_mail, limit_rates, sign_up

# An employee without the permission, or a resident with it, cannot open the permit and is not told about it.
KINDS = [("admin_staff", (), True), ("non_admin_staff", ("permits.manage",), True), ("non_admin_staff", (), False),
         ("applicant", ("permits.manage",), False), ("read_only", ("permits.manage",), False)]
people = pytest.mark.parametrize(("role", "permissions", "is_staff"), KINDS)


def step(client, permit, **body):
    return ok(client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Plan check", **body}), 201)


def last_step(permit):
    return sql("SELECT id FROM permit_workflow_steps WHERE permit_id = %s ORDER BY id DESC", permit["id"])[0]


def assign(client, permit, person):
    """A step given to this person, whether or not they may have one."""
    step(client, permit)
    sql("UPDATE permit_workflow_steps SET assigned_to = %s WHERE id = %s", person.user["username"], last_step(permit))


def was_mailed(mail, person):
    return any(person.user["email"] in to for to, _, _ in mail)


@people
def test_watchers(admin_client, applicant_client, api_app, monkeypatch, role, permissions, is_staff):
    permit = make_permit(admin_client, applicant_client)
    person = sign_up(api_app, role, *permissions)
    url = f"/api/permits/{permit['id']}"
    res = admin_client.put(f"{url}/watchers", json={"user_ids": [person.user["id"]]})
    assert res.status_code == (200 if is_staff else 400), res.text
    assert sql("SELECT count(*) FROM permit_watchers WHERE permit_id = %s", permit["id"]) == (int(is_staff),)
    # Someone who lost their access may still be on the list.
    sql("INSERT INTO permit_watchers (permit_id, user_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", permit["id"], person.user["id"])
    mail = catch_mail(monkeypatch)
    step(admin_client, make_permit(admin_client, applicant_client))
    assert not was_mailed(mail, person)  # another permit, which they do not watch
    step(admin_client, permit)
    assert was_mailed(mail, person) == is_staff
    ok(admin_client.put(f"{url}/watchers", json={"user_ids": [person.user["id"]]}))  # already chosen: dropped, not refused
    assert sql("SELECT count(*) FROM permit_watchers WHERE permit_id = %s", permit["id"]) == (int(is_staff),)


@people
def test_sending_for_review(admin_client, applicant_client, api_app, monkeypatch, role, permissions, is_staff):
    permit = make_permit(admin_client, applicant_client)
    person = sign_up(api_app, role, *permissions)
    mail = catch_mail(monkeypatch)
    res = admin_client.post(f"/api/permits/{permit['id']}/send-for-review", json={"user_ids": [person.user["id"]]})
    assert res.status_code == (200 if is_staff else 400)
    assert was_mailed(mail, person) == is_staff


@pytest.mark.parametrize(("role", "title", "job"), [
    ("admin_staff", " Plan Reviewer ", "Plan Reviewer"), ("admin_staff", "", "Admin Staff"), ("non_admin_staff", " ", "Staff")])
def test_the_step_of_somebody_asked_by_name_is_named_for_their_job(admin_client, applicant_client, api_app, role, title, job):
    permit = make_permit(admin_client, applicant_client)
    person = sign_up(api_app, role, "permits.manage", title=title)
    ok(admin_client.post(f"/api/permits/{permit['id']}/send-for-review", json={"user_ids": [person.user["id"]]}))
    assert sql("SELECT department, step_name FROM permit_workflow_steps WHERE id = %s", last_step(permit)) == (job, f"{job} Review")


@people
@pytest.mark.parametrize("how", ["added in progress", "started", "next in line"])
def test_steps(admin_client, applicant_client, api_app, monkeypatch, role, permissions, is_staff, how):
    permit = make_permit(admin_client, applicant_client)
    person = sign_up(api_app, role, *permissions)
    name = person.user["username"]
    url = f"/api/permits/{permit['id']}/workflow"
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])
    mail = catch_mail(monkeypatch)
    if not is_staff:
        # Refused now. An older step may still name them.
        refused = admin_client.post(url, json={"step_name": "Plan check", "assigned_to": name, "status": "in_progress"})
        assert refused.status_code == 400 and refused.json()["detail"][0]["loc"][-1] == "assigned_to", refused.text
    if how == "added in progress":
        if is_staff:
            step(admin_client, permit, assigned_to=name, status="in_progress")
    elif how == "started":
        assign(admin_client, permit, person)
        ok(admin_client.patch(f"{url}/{last_step(permit)}", json={"status": "in_progress"}))
    else:
        step(admin_client, permit)
        first = last_step(permit)
        assign(admin_client, permit, person)
        ok(admin_client.patch(f"{url}/{first}", json={"status": "approved"}))
    assert was_mailed(mail, person) == is_staff


@people
def test_a_step_or_permit_is_assigned_only_to_somebody_who_can_open_it(admin_client, applicant_client, api_app, role, permissions, is_staff):
    permit = make_permit(admin_client, applicant_client)
    name = sign_up(api_app, role, *permissions).user["username"]
    wanted = 200 if is_staff else 400
    url = f"/api/permits/{permit['id']}"
    assert admin_client.patch(f"{url}/workflow/{last_step(permit)}", json={"assigned_to": name}).status_code == wanted
    assert admin_client.patch(url, json={"assigned_to": f"admin, {name}"}).status_code == wanted
    assert admin_client.patch(f"{url}/workflow/{last_step(permit)}", json={"assigned_to": ""}).status_code == 200


def test_a_name_on_a_step_that_has_since_left_does_not_stop_other_changes(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permit_workflow_steps SET assigned_to = 'gone' WHERE permit_id = %s", permit["id"])
    ok(admin_client.patch(f"/api/permits/{permit['id']}/workflow/{last_step(permit)}", json={"assigned_to": "gone", "notes": "Call them"}))


@people
def test_the_screens_offer_the_same_people(admin_client, api_app, role, permissions, is_staff):
    name = sign_up(api_app, role, *permissions).user["username"]
    assert (name in {u["username"] for u in ok(admin_client.get("/api/permits/staff-users"))}) == is_staff


def test_somebody_whose_account_is_off_is_not_offered_work(admin_client, api_app):
    here, away = (sign_up(api_app, "admin_staff").user for _ in range(2))
    sql("UPDATE users SET is_active = FALSE WHERE id = %s", away["id"])
    offered = {u["username"] for u in ok(admin_client.get("/api/permits/staff-users"))}
    assert here["username"] in offered and away["username"] not in offered


def test_a_reviewer_who_left_is_kept_only_on_the_type_that_names_them(admin_client):
    for name, steps in (("Docks", '[{"step_name": "Look", "assigned_to": "gone"}]'), ("Signs", "[]")):
        kind = ok(admin_client.post("/api/permits/admin/types", json={"name": name}), 201)["id"]
        sql("UPDATE permit_types SET workflow_template = %s::jsonb WHERE id = %s", steps, kind)
        saved = admin_client.patch(f"/api/permits/admin/types/{kind}", json={"workflow_template": [{"step_name": "Look", "assigned_to": "gone"}]})
        assert saved.status_code == (200 if name == "Docks" else 400), saved.text


def test_a_payment_request_counts_as_sent_only_when_somebody_was_emailed(api_app, monkeypatch):
    from app.modules.permits import notices

    permit = {"id": 1, "fee_summary": {"balance_due_cents": 500, "escrow_shortfall_due_cents": 0}}
    for emailed in (0, 1):
        monkeypatch.setattr(notices, "send_direct_email", lambda *_, n=emailed, **__: n)
        assert notices.send_permit_payment_request("pat@example.com", permit, {"payable": True}) is bool(emailed)


def test_the_same_batch_is_refused_twice_only_where_limits_are_on(api_app, monkeypatch):
    from app.refusals import Refusal

    from app.modules.permits.notices import refuse_repeat

    refuse_repeat("reminders", "These reminders were")
    refuse_repeat("reminders", "These reminders were")
    limit_rates(monkeypatch)
    refuse_repeat("reminders", "These reminders were")
    with pytest.raises(Refusal, match="recently sent"):
        refuse_repeat("reminders", "These reminders were")


def test_a_permit_type_names_only_reviewers_but_keeps_one_who_left(admin_client, applicant_client, api_app):
    reviewer = sign_up(api_app, "non_admin_staff", "permits.manage").user
    type_id = make_permit(admin_client, applicant_client)["permit_type_id"]
    url = f"/api/permits/admin/types/{type_id}"
    steps = [{"step_name": "Check", "department": "", "assigned_to": reviewer["username"]}]
    ok(admin_client.patch(url, json={"workflow_template": steps}))
    assert admin_client.patch(url, json={"workflow_template": [*steps, {"step_name": "Two", "assigned_to": "nobody_here"}]}).status_code == 400
    new = {"name": "Porch", "workflow_template": [{"step_name": "Two", "assigned_to": "nobody_here"}]}
    assert admin_client.post("/api/permits/admin/types", json=new).status_code == 400
    sql("UPDATE users SET is_active = FALSE WHERE id = %s", reviewer["id"])
    ok(admin_client.patch(url, json={"workflow_template": [*steps, {"step_name": "Two", "assigned_to": ""}]}))
