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

ComplianceResult = Literal["pending", "passed", "failed", "conditional"]
ComplianceStatus = Literal["active", "non_compliant", "suspended", "inactive"]
FeeItemStatus = Literal["unpaid", "paid", "waived"]
ContractorStatus = Literal["active", "pending", "suspended", "expired", "revoked"]
PermitKind = Literal["construction", "annual_license"]
ExpirationRule = Literal["none", "calendar_year", "one_year"]
PricingMode = Literal["fixed_instant", "base_plus_review", "quote_required", "valuation"]
ApproverRole = Literal["building_inspector", "city_engineer", "zoning_admin", "clerk"]
PermitStatus = Literal[
    "draft", "submitted", "under_review", "needs_info", "approved", "issued", "denied", "closed", "withdrawn", "revoked", "expired", "cancelled",
]
StepStatus = Literal["pending", "in_progress", "approved", "revisions_required", "na"]
InspectionResult = Literal["scheduled", "passed", "failed", "partial", "cancelled"]
FeeEntryType = Literal["fee", "payment", "refund", "waiver", "escrow_deposit", "escrow_refund", "escrow_charge", "adjustment"]
FeeCategory = Literal["base_permit", "state_surcharge", "admin", "planner", "engineer", "consultant", "other"]
LinkType = Literal["enables", "related"]
PermitPaymentStatus = Literal["unpaid", "paid", "waived", "refunded"]
AsBuiltStatus = Literal["not_required", "pending_submission", "under_review", "revision_requested", "approved"]
RevokedFrom = Literal["", PermitStatus]
ConditionKind = Literal["condition", "recording"]
HoldStep = Literal["issued", "closed", "none"]
# Empty on an annual license, which does not ask, and on applications from before it was recorded.
PerformedBy = Literal["", "contractor", "owner"]
# What a kind of permit asks of its contractor before it is issued.
ContractorRegistration = Literal["not_needed", "warn", "required"]

# No column holds these.
ConditionState = Literal["open", "met", "continuing"]
AgencyApprovalState = Literal["awaited", "received", "expired", "not_required"]
ContractorStanding = Literal["", "registered", "pending", "not_registered", "owner"]
ComplianceDue = Literal["ok", "due_soon", "overdue", "unscheduled", "non_compliant", "suspended", "inactive"]
InspectionState = Literal["requested", "planned", "scheduled", "passed", "failed", "partial", "cancelled"]
ChecklistStatus = Literal["pending", "pass", "fail", "na"]
LinkDirection = Literal["prerequisite", "enables", "related"]
CertificateState = Literal["needs_reason", "override", "passed"]
OccupancyCertificate = Literal["", "needs_reason", "costs_unpaid", "override", "passed"]
ClockStart = Literal["submitted", "complete"]
Urgency = Literal["not_started", "ok", "warning", "overdue", "completed"]
RenewalKind = Literal["business_license", "compliance_program", "contractor"]
CustomFieldType = Literal[
    "text", "textarea", "number", "date", "yes_no_explain", "impervious_table", "name", "email", "phone", "address",
]
