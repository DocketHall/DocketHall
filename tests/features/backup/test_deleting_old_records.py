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

"""What the daily job deletes for good once a city's retention periods are over, and what it must never touch."""

import json

import pytest

from tests.support.complaints import attach, audits, file_complaint, say, stored
from tests.support.payments import ok, sql, uid
from tests.support.platform import another_city, fail_writes_to, store
from tests.support.questions import agree

YEARS = 3
JUST_OLD_ENOUGH = f"{YEARS} years 1 minute"
NOT_YET = f"{YEARS} years -1 minute"
LONG_AGO = "20 years"
ALL = {"retention_enabled": True, "retention_complaints_years": YEARS, "retention_foia_years": YEARS, "retention_audit_years": YEARS}


@pytest.fixture(autouse=True)
def _started(api_client):
    """The database is ready."""


def keep_for(**policy):
    sql("INSERT INTO core_integrations (provider, enabled, api_key, config) VALUES ('offsite_backup_policy', FALSE, '', %s::jsonb) "
        "ON CONFLICT (provider) DO UPDATE SET config = EXCLUDED.config", json.dumps(policy))


def run_daily_jobs():
    """Let a day pass, and the background work come round."""
    from app import background

    sql("UPDATE core_job_runs SET last_run_at = now() - interval '2 days', run_on = run_on - 2")
    background.run_daily_jobs_for_all_tenants()


def complaint(status="resolved", changed=LONG_AGO) -> int:
    return sql("INSERT INTO complaints (complaint_number, status, updated_at, created_at) "
               "VALUES (%s, %s, now() - %s::interval, now() - interval '30 years') RETURNING id", f"C-{uid()}", status, changed)[0]


def records_request(status="fulfilled", changed=LONG_AGO, file="") -> int:
    if file:
        store(file, b"the answer")
    return sql("INSERT INTO public_records_requests (request_number, requester_name, subject, status, updated_at, created_at, "
               "fulfillment_object_key) VALUES (%s, 'Pat', 'Budget', %s, now() - %s::interval, now() - interval '30 years', %s) RETURNING id",
               f"R-{uid()}", status, changed, file)[0]


def audit_entry(made=LONG_AGO) -> int:
    return sql("INSERT INTO core_audit_log (action, summary, created_at) VALUES ('test.old', 'Something', now() - %s::interval) RETURNING id",
               made)[0]


def left(table) -> set[int]:
    return set(sql(f"SELECT COALESCE(array_agg(id), '{{}}') FROM {table}")[0])


def everything_old() -> dict[str, int]:
    return {"complaints": complaint(), "public_records_requests": records_request(), "core_audit_log": audit_entry()}


def is_kept(rows) -> list[bool]:
    return [number in left(table) for table, number in rows.items()]


@pytest.mark.parametrize("policy", [
    None,
    {**ALL, "retention_enabled": False},
    {"retention_enabled": True},
    {**ALL, "retention_complaints_years": 0, "retention_foia_years": 0, "retention_audit_years": 0},
], ids=["never set", "switched off", "no periods", "zero means for ever"])
def test_nothing_is_deleted_unless_the_city_asks_for_it(policy):
    if policy is not None:
        keep_for(**policy)
    rows = everything_old()
    run_daily_jobs()
    assert is_kept(rows) == [True, True, True]
    assert audits("backup.run_retention") == []


@pytest.mark.parametrize(("setting", "table"), [
    ("retention_complaints_years", "complaints"),
    ("retention_foia_years", "public_records_requests"),
    ("retention_audit_years", "core_audit_log"),
])
def test_each_period_deletes_only_its_own_kind(setting, table):
    keep_for(retention_enabled=True, **{setting: YEARS})
    rows = everything_old()
    run_daily_jobs()
    assert {name for name, number in rows.items() if number not in left(name)} == {table}


@pytest.mark.parametrize(("make", "table"), [
    (lambda when: complaint(changed=when), "complaints"),
    (lambda when: records_request(changed=when), "public_records_requests"),
    (audit_entry, "core_audit_log"),
], ids=["complaints", "records requests", "audit entries"])
def test_a_record_goes_only_when_its_whole_period_is_over(make, table):
    keep_for(**ALL)
    old, young = make(JUST_OLD_ENOUGH), make(NOT_YET)
    run_daily_jobs()
    assert old not in left(table)
    assert young in left(table)


def _statuses(table) -> list[str]:
    """Every status the database allows, so a new one has to be placed here too."""
    rule = sql("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = %s", f"{table}_status_allowed")[0]
    return rule.split("'")[1::2]


@pytest.mark.parametrize(("make", "table", "finished"), [
    (complaint, "complaints", {"resolved", "dismissed"}),
    (records_request, "public_records_requests", {"fulfilled", "denied"}),
])
def test_unfinished_work_is_kept_however_old_it_is(make, table, finished):
    keep_for(**ALL)
    made = {status: make(status) for status in _statuses(table)}
    assert finished < set(made)
    run_daily_jobs()
    assert {status for status, number in made.items() if number not in left(table)} == finished


def _age_and_close(case):
    sql("UPDATE complaints SET status = 'resolved', updated_at = now() - interval '20 years' WHERE id = %s", case["id"])


def test_a_closed_case_that_is_used_again_is_not_old(admin_client):
    keep_for(**ALL)
    cases = {name: file_complaint(admin_client, "") for name in ("untouched", "reopened", "closed again", "message", "file")}
    for case in cases.values():
        _age_and_close(case)
    url = lambda name: f"/api/complaints/{cases[name]['id']}"  # noqa: E731
    for name in ("reopened", "closed again"):
        ok(admin_client.patch(url(name), json={"status": "investigating"}))
    ok(admin_client.patch(url("closed again"), json={"status": "resolved", "final_resolution": "Done"}))
    assert say(admin_client, cases["message"]).status_code in (200, 201)
    ok(attach(admin_client, cases["file"]))
    run_daily_jobs()
    assert {name for name, case in cases.items() if case["id"] not in left("complaints")} == {"untouched"}


def test_everything_in_a_deleted_complaint_goes_and_nothing_of_another(admin_client):
    keep_for(**ALL)
    parts = ("complaint_documents", "complaint_messages", "complaint_activity_log", "complaint_reinspections")
    count = lambda case: [sql(f"SELECT count(*) FROM {t} WHERE complaint_id = %s", case["id"])[0] for t in parts]  # noqa: E731

    def full_case(raw):
        case = file_complaint(admin_client, "")
        ok(attach(admin_client, case, raw=raw))
        assert say(admin_client, case).status_code in (200, 201)
        sql("INSERT INTO complaint_reinspections (complaint_id, inspect_date) VALUES (%s, '2020-01-01')", case["id"])
        assert all(count(case))
        return case

    kept = full_case(b"kept")
    sql("UPDATE complaints SET status = 'resolved' WHERE id = %s", kept["id"])
    files = stored()
    gone, before = full_case(b"gone"), count(kept)
    order = sql("INSERT INTO public_works_orders (work_order_number, description, source_complaint_id) VALUES ('W-1', 'Mow', %s) RETURNING id",
                gone["id"])[0]
    _age_and_close(gone)
    run_daily_jobs()
    assert count(gone) == [0, 0, 0, 0]
    assert count(kept) == before
    assert stored() == files
    assert sql("SELECT source_complaint_id FROM public_works_orders WHERE id = %s", order) == (None,)


def test_the_answer_to_a_deleted_records_request_goes_with_it():
    keep_for(**ALL)
    records_request(file="records/gone.pdf")
    records_request("in_review", file="records/open.pdf")
    records_request(changed=NOT_YET, file="records/recent.pdf")
    run_daily_jobs()
    assert set(stored()) == {"records/open.pdf", "records/recent.pdf"}


def test_one_city_never_deletes_the_records_of_another(monkeypatch):
    from app import tenancy

    with another_city(monkeypatch) as (slug, schema):
        def there(call):
            with tenancy.tenant_context(slug, schema):
                return call()

        here, over_there = everything_old(), there(everything_old)
        there(lambda: keep_for(**ALL))
        run_daily_jobs()
        there(run_daily_jobs)
        assert is_kept(here) == [True, True, True]
        assert there(lambda: is_kept(over_there)) == [False, False, False]


def test_the_audit_log_says_what_the_daily_job_deleted():
    keep_for(**ALL)
    run_daily_jobs()
    assert audits("backup.run_retention") == []
    complaint()
    complaint()
    records_request()
    audit_entry()
    run_daily_jobs()
    assert audits("backup.run_retention") == [("system", "backup.run_retention", "backup_policy", "")]
    assert sql("SELECT summary FROM core_audit_log WHERE action = 'backup.run_retention'") == ("Pruned complaints=2, foia=1, audit=1",)


def test_a_run_started_by_hand_is_recorded_once_under_that_persons_name(admin_client):
    keep_for(**{**ALL, "retention_enabled": False})
    old = complaint()
    done = ok(agree(admin_client, "POST", "/api/backup/run-retention"))
    assert (done["complaints_pruned"], done["foia_pruned"], done["audit_pruned"]) == (1, 0, 0)
    assert old not in left("complaints")
    ok(agree(admin_client, "POST", "/api/backup/run-retention"))
    assert audits("backup.run_retention") == [("admin", "backup.run_retention", "backup_policy", "")] * 2


def test_a_run_that_fails_half_way_deletes_nothing(admin_client):
    keep_for(**ALL)
    case = file_complaint(admin_client, "")
    ok(attach(admin_client, case))
    _age_and_close(case)
    records_request(file="records/answer.pdf")
    files, before = stored(), (left("complaints"), left("public_records_requests"))
    audit_entry()
    fail_writes_to("core_audit_log")
    run_daily_jobs()
    assert (left("complaints"), left("public_records_requests")) == before
    assert stored() == files
    assert "disk full" in sql("SELECT last_error FROM core_job_runs WHERE job_key = 'retention_policies'")[0]
    assert "last_retention_run_at" not in sql("SELECT config FROM core_integrations WHERE provider = 'offsite_backup_policy'")[0]


def test_a_file_that_cannot_be_deleted_does_not_stop_the_others(monkeypatch):
    from app import storage

    keep_for(**ALL)
    for name in ("a", "b", "c"):
        records_request(file=f"records/{name}.pdf")
    remove = storage.TenantStorage.remove_object

    def flaky(self, bucket, key, *args, **kwargs):
        if key.endswith("b.pdf"):
            raise OSError("storage is busy")
        return remove(self, bucket, key, *args, **kwargs)

    monkeypatch.setattr(storage.TenantStorage, "remove_object", flaky)
    run_daily_jobs()
    assert left("public_records_requests") == set()
    assert set(stored()) == {"records/b.pdf"}


def test_an_unfinished_complaint_keeps_its_files_however_old_it_is(admin_client):
    keep_for(**ALL)
    case = file_complaint(admin_client, "")
    ok(attach(admin_client, case))
    sql("UPDATE complaints SET updated_at = now() - interval '20 years' WHERE id = %s", case["id"])
    files = stored()
    run_daily_jobs()
    assert case["id"] in left("complaints")
    assert stored() == files


def test_a_demo_site_deletes_nothing_however_old(monkeypatch):
    from app.backup.offsite import run_retention_policies

    keep_for(**ALL)
    rows = everything_old()
    monkeypatch.setenv("DEMO_MODE", "true")
    assert run_retention_policies(force=True) == {"ran": False, "reason": "demo_mode"}
    assert is_kept(rows) == [True, True, True]
