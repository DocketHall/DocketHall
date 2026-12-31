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

"""The values that a field can have. The web app's types come from these."""

from typing import Literal

ComplaintStatus = Literal[
    "submitted", "investigating", "informal_resolution", "notice_of_violation", "hearing_requested", "council_review", "resolved", "dismissed",
]
EnforcementStage = Literal[
    "intake", "courtesy_warning", "reinspection", "formal_nov", "citation", "abatement", "closed",
]
IntakeChannel = Literal["written", "oral", "anonymous"]
DocumentCategory = Literal["evidence", "notice_of_violation", "correspondence", "investigation_report", "other"]
ReinspectionOutcome = Literal["scheduled", "in_compliance", "non_compliant", "extended"]
WorkOrderStatus = Literal["open", "assigned", "in_progress", "completed", "cancelled"]
WorkOrderPriority = Literal["low", "normal", "high", "urgent", "emergency"]
AssetStatus = Literal["operational", "needs_maintenance", "out_of_service", "retired"]
AssetCondition = Literal["excellent", "good", "fair", "poor", "critical"]
