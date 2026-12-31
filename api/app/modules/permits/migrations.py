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

"""Changes to the permit tables since they were first released."""
from ...migrations import Migration
from ...text_to_dates import TextToDates

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version="0001",
        name="days_to_decide",
        # Every permit used to have 60 days, or 120 once extended, from its complete date. Those whose clock runs keep
        # that as their own numbers. Which types have a deadline is for the city to say.
        up="""
        ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS decision_days INTEGER
            CONSTRAINT permit_types_decision_days_allowed CHECK (decision_days BETWEEN 1 AND 730);
        ALTER TABLE permit_types ADD COLUMN IF NOT EXISTS decision_days_extended INTEGER
            CONSTRAINT permit_types_decision_days_extended_allowed CHECK (
                decision_days_extended IS NULL
                OR (decision_days IS NOT NULL AND decision_days_extended > decision_days AND decision_days_extended <= 730)
            );
        UPDATE permits
        SET planning_data = planning_data || '{"decision_days": 60, "decision_days_extended": 120}'::jsonb
        WHERE COALESCE(planning_data->>'complete_date', '') <> '' AND planning_data->'decision_days' IS NULL;
        """,
        repeat_on_restore=True,
    ),
    TextToDates(
        version="0002",
        name="inspection_days",
        columns=(
            ("permit_inspections", "scheduled_date"),
        ),
    ),
    Migration(
        version="0003",
        name="item_fee_formulas",
        up="ALTER TABLE permit_uses ADD COLUMN IF NOT EXISTS fee_formula TEXT NOT NULL DEFAULT '';",
    ),
)
