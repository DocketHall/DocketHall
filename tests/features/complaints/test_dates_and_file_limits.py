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

"""The dates a notice and a visit accept, and the size of file a case takes."""

from datetime import timedelta

import pytest
from app.civic_time import city_today
from app.dates import in_words

from tests.support.clock import set_clock
from tests.support.complaints import attach, file_complaint, stored
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.uploads import limit_size, refusal

URL = "/api/complaints"


def day(offset):
    return (city_today() + timedelta(days=offset)).isoformat()


@pytest.fixture()
def case(admin_client):
    return file_complaint(admin_client, path="", subject_property_address="12 Elm St", ordinance_section="Sec. 4-2")


def issue(client, case, **over):
    return agree(client, "POST", f"{URL}/{case['id']}/nov", json={
        "issuing_official": "Code Officer", "required_action": "Mow", "observed_violation": "Tall grass",
        "violation_datetime": "2026-01-05", "compliance_deadline": day(14), **over})


@pytest.mark.parametrize("blank", ["issuing_official", "required_action", "observed_violation", "compliance_deadline"])
def test_a_notice_needs_its_official_action_and_deadline(admin_client, case, blank):
    res = issue(admin_client, case, **{blank: "  "})
    assert res.status_code in (400, 422)
    assert [problem["loc"] for problem in res.json()["detail"]] == [["body", blank]]


@pytest.mark.parametrize(("offset", "status", "refusal"), [
    (-1, 400, "Compliance deadline cannot be in the past"),
    (0, 200, None),
    (60, 200, None),
    (61, 400, "Compliance deadline cannot exceed 60 days from the Notice date"),
])
def test_the_compliance_deadline_has_a_first_and_a_last_day(admin_client, case, offset, status, refusal):
    res = issue(admin_client, case, compliance_deadline=day(offset))
    assert res.status_code == status, res.text
    assert refusal is None or res.json()["detail"] == refusal


def test_a_city_with_no_longest_deadline_accepts_a_far_one(admin_client, case):
    ok(admin_client.put(f"{URL}/settings", json={"max_compliance_days": 0}))
    ok(issue(admin_client, case, compliance_deadline=day(400)))


def test_a_violation_seen_this_very_minute_is_accepted(admin_client, case, monkeypatch):
    set_clock(monkeypatch, "2026-03-11T15:00:00+00:00")
    ok(issue(admin_client, case, violation_datetime="2026-03-11T10:00", compliance_deadline="2026-03-20"))


def test_a_visit_due_today_is_not_overdue(admin_client, case):
    ok(admin_client.patch(f"{URL}/{case['id']}", json={"reinspection_date": day(0)}))
    assert [q["is_overdue"] for q in ok(admin_client.get(f"{URL}/reinspections/queue"))] == [False]


def extend(client, case, current, new):
    sql("UPDATE complaints SET reinspection_date = %s WHERE id = %s", current, case["id"])
    return client.post(f"{URL}/{case['id']}/reinspections", json={"outcome": "extended", "inspect_date": new})


def test_an_extension_must_be_later_than_the_current_date(admin_client, case):
    res = extend(admin_client, case, day(10), day(10))
    assert (res.status_code, res.json()["detail"]) == (400, f"The new deadline must be after the current one ({in_words(day(10))})")


def test_a_date_that_has_passed_can_be_extended_to_today(admin_client, case):
    ok(extend(admin_client, case, day(-1), day(0)), 201)


def test_a_file_exactly_at_the_size_limit_is_kept_whole(admin_client, case, monkeypatch):
    limit_size(monkeypatch, "COMPLAINT_FILE", len(b"evidence"))
    ok(attach(admin_client, case, b"evidence"))
    assert list(stored().values()) == [b"evidence"]


def test_evidence_that_grows_past_the_limit_when_cleaned_is_refused(admin_client, case, monkeypatch):
    from app.modules.complaints import documents

    limit_size(monkeypatch, "COMPLAINT_FILE", len(b"evidence"))
    monkeypatch.setattr(documents, "without_private_details", lambda name, raw: raw + b"!")
    assert refusal(attach(admin_client, case, b"evidence", doc_category="evidence"))[:2] == (413, "file")
    assert stored() == {}


@pytest.mark.parametrize(("raw", "status"), [(b"evidence!", 413), (b"", 400)])
def test_a_file_that_is_too_big_or_empty_is_refused(admin_client, case, monkeypatch, raw, status):
    limit_size(monkeypatch, "COMPLAINT_FILE", len(b"evidence"))
    res = attach(admin_client, case, raw)
    assert refusal(res)[:2] == (status, "file")
    assert stored() == {}
