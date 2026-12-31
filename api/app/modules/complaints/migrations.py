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

"""Changes to the tables of complaints and code enforcement since they were first released."""
from ...migrations import Migration
from ...schema_changes.text_to_cents import OldAmount, TextToCents, one_amount
from ...schema_changes.text_to_dates import TextToDates

MIGRATIONS: tuple[Migration, ...] = (
    TextToDates(
        version="0001",
        name="case_dates",
        columns=(
            ("complaints", "date_observed"),
            ("complaints", "nov_compliance_deadline"),
            ("complaints", "council_meeting_date"),
            ("complaints", "reinspection_date"),
            ("complaint_reinspections", "inspect_date"),
        ),
    ),
    TextToCents(version="0002", name="work_order_costs_in_cents", amounts=(
        OldAmount(
            "public_works_orders", "estimated_cost", (("estimated_cost_cents", "BIGINT CHECK (estimated_cost_cents >= 0)"),),
            one_amount("estimated_cost_cents"),
        ),
    )),
)
