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

"""What a module supplies fits the shared code that uses it."""

from app import registry
from app.backup.offsite import BackupPolicyIn
from app.search_models import PerformanceOut, PerformanceSummaryOut


def test_each_performance_report_is_in_the_public_answer():
    reports = [m.public.performance for m in registry.get_all_registered_modules() if m.public.performance]
    assert reports
    assert {report.key for report in reports} <= PerformanceOut.model_fields.keys()
    assert {report.summary_key for report in reports} <= PerformanceSummaryOut.model_fields.keys()


def test_a_city_can_set_the_years_for_each_kind_of_old_record():
    rules = [rule for m in registry.get_all_registered_modules() for rule in m.retention]
    assert rules
    assert {rule.setting for rule in rules} <= BackupPolicyIn.model_fields.keys()
