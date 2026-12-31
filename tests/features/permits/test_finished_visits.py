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

"""What is asked before a visit gets its result. The inspector's screen keeps a copy of one rule, to work offline."""

import json

import pytest

from fastapi import HTTPException
from tests.support.paths import REPO
from tests.support.payments import make_permit, ok, sql
from tests.support.questions import agree

REASONS = json.loads((REPO / "tests/fixtures/visit_reasons.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", REASONS)
def test_a_visit_that_did_not_pass_says_why(case):
    """`web/src/modules/permits/tabs/visitReason.ts` is tested on the same cases."""
    from app.modules.permits.inspections.visit_rules import require_reason

    refused = False
    try:
        require_reason(case["result"], [{"item": "x", "status": s} for s in case["checklist"]], case["notes"])
    except HTTPException:
        refused = True
    assert refused is case["asked"]


def visit(admin, applicant, statuses):
    permit = make_permit(admin, applicant)
    sql("UPDATE permits SET status = 'issued' WHERE id = %s", permit["id"])
    url = f"/api/permits/{permit['id']}/inspections"
    items = [{"item": f"Item {n}", "status": s} for n, s in enumerate(statuses)]
    added = ok(admin.post(url, json={"inspection_type": "Framing", "checklist": items}), 201)
    return f"{url}/{added['inspections'][0]['id']}"


def result(admin, url):
    permit_url, visit_id = url.split("/inspections/")
    return next(i["result"] for i in ok(admin.get(permit_url))["inspections"] if i["id"] == int(visit_id))


def test_passing_with_open_items_is_asked_on_every_way_in(admin_client, applicant_client):
    url = visit(admin_client, applicant_client, ["pass", "na", "pending"])
    asked = admin_client.patch(url, json={"result": "passed"})
    question = asked.json()["question"]
    assert (question["title"], question["because"], question["reason"]) == (
        "Pass Framing with checklist items open?", ["1 of 3 checklist items are not marked Pass or N/A."], "")
    assert result(admin_client, url) == "scheduled"
    ok(agree(admin_client, "PATCH", url, json={"result": "passed"}))
    assert result(admin_client, url) == "passed"
    ok(admin_client.patch(url, json={"result": "passed", "notes": "Straps added"}))  # already passed


def test_the_checklist_sent_with_the_result_counts(admin_client, applicant_client):
    url = visit(admin_client, applicant_client, ["pending"])
    ok(admin_client.patch(url, json={"result": "passed", "checklist": [{"item": "Item 0", "status": "pass"}]}))
    failed = visit(admin_client, applicant_client, ["fail"])
    ok(admin_client.patch(failed, json={"result": "failed"}))  # only a pass is asked about


def test_a_past_visit_added_as_passed_is_asked_about_its_own_items_only(admin_client, applicant_client):
    url = visit(admin_client, applicant_client, []).split("/inspections/")[0] + "/inspections"
    body = {"inspection_type": "Setback", "result": "passed"}
    ok(admin_client.post(url, json=body), 201)
    assert admin_client.post(url, json={**body, "checklist": [{"item": "Pins", "status": "pending"}]}).json()["question"]
