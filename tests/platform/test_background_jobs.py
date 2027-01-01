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


"""Work the server does by itself is off in the demo."""

from tests.support.agendas import make_agenda
from tests.support.payments import make_permit, sql
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401


def test_no_renewals_are_billed_in_the_demo(admin_client, monkeypatch):
    from app.modules.permits.renewals.renewing import run_recurring_renewals

    permit = make_permit(admin_client, admin_client)["id"]
    sql("UPDATE permits SET status = 'issued', permit_kind = 'annual_license', expires_at = CURRENT_DATE + 10 WHERE id = %s", permit)
    monkeypatch.setenv("DEMO_MODE", "true")
    assert run_recurring_renewals()["created_bills"] == 0
    assert sql("SELECT count(*) FROM municipal_bills")[0] == 0
    monkeypatch.setenv("DEMO_MODE", "false")
    assert run_recurring_renewals()["created_bills"] == 1


def test_no_agendas_are_published_in_the_demo(admin_client, monkeypatch):
    from app.modules.agendas.publishing import run_scheduled_publishing

    agenda = make_agenda(admin_client)["id"]
    sql("UPDATE agendas SET scheduled_publish_at = now() - interval '1 hour' WHERE id = %s", agenda)
    monkeypatch.setenv("DEMO_MODE", "true")
    assert run_scheduled_publishing() == 0
    assert sql("SELECT finalized_at FROM agendas WHERE id = %s", agenda)[0] is None
    monkeypatch.setenv("DEMO_MODE", "false")
    assert run_scheduled_publishing() == 1
    assert sql("SELECT finalized_at FROM agendas WHERE id = %s", agenda)[0] is not None


def test_no_daily_summary_is_sent_in_the_demo(admin_client, monkeypatch):
    from app.modules.permits.reports import operational as operational_report

    sent = []
    monkeypatch.setattr(operational_report, "send_notification_email", lambda _topic, subject, *_a, **_k: sent.append(subject) or 1)
    sql("INSERT INTO contractor_licenses (license_number, business_name, license_expires_at) VALUES ('L-1', 'Fence Co', CURRENT_DATE - 1)")
    monkeypatch.setenv("DEMO_MODE", "true")
    assert operational_report.run_daily_compliance_digest()["sent"] is False
    assert sent == []
    monkeypatch.setenv("DEMO_MODE", "false")
    assert operational_report.run_daily_compliance_digest()["sent"] is True
    assert len(sent) == 1


def test_no_late_cases_are_reported_in_the_demo(admin_client, monkeypatch):
    from app import sla

    rule = sql("SELECT rule_key FROM core_sla_rules ORDER BY rule_key LIMIT 1")[0]
    sql("UPDATE core_sla_rules SET enabled = TRUE, auto_escalate = TRUE, escalation_email = 'chief@example.com' WHERE rule_key = %s", rule)
    late = {"rule_key": rule, "severity": "overdue", "reference": "P-1", "title": "Deck", "due_date": "2020-01-01", "days_remaining": -5}
    monkeypatch.setattr(sla, "evaluate_sla_alerts", lambda _conn: {"alerts": [late], "summary": {"overdue": 1, "warning": 0}})
    sent = []
    monkeypatch.setattr(sla, "send_notification_email", lambda *_a, **_k: sent.append(1) or 1)
    monkeypatch.setenv("DEMO_MODE", "true")
    sla.run_sla_escalation_digest()
    assert sent == []
    monkeypatch.setenv("DEMO_MODE", "false")
    sla.run_sla_escalation_digest()
    assert sent == [1]
