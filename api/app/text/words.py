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

"""What people read in place of a stored code, such as "Partly paid" for ``partial``: one list per kind of code.

Screens, papers, emails and the assistant all take their words from here. The web app has the same lists in
``web/src/core/words.json``; ``python -m app.text.words > web/src/core/words.json`` writes it, and a rule test compares them.
The programs that read untrusted PDFs load this file too, so it must not import the application.
"""

import json
from typing import Literal

_PAYMENT = {"unpaid": "Unpaid", "paid": "Paid", "waived": "Waived", "refunded": "Refunded", "partial_refund": "Partly refunded"}
_COMPLIANCE = {"active": "Active", "non_compliant": "Non-Compliant", "suspended": "Suspended", "inactive": "Inactive"}

WORDS: dict[str, dict[str, str]] = {
    "bill_type": {"utility": "Utility Bill", "citation": "Municipal Citation", "license": "License Renewal", "misc": "Misc. Fee"},
    "bill_status": {
        "unpaid": "Unpaid", "partial": "Partly paid", "paid": "Paid", "waived": "Waived", "refunded": "Refunded & cancelled",
        "rolled_over": "Rolled over to next statement", "certified_to_tax": "Certified to property tax",
    },
    "dispute_status": {"contested": "Contested", "upheld": "Upheld", "dismissed": "Dismissed", "waived": "Waived"},
    "payment_status": _PAYMENT,
    "spending_status": {"open": "Open", "closed": "Closed"},
    "spending_level": {"no_limit": "No limit set", "within": "Within the limit", "near": "Near the limit", "over": "Over the limit"},
    "payment_method": {
        "check": "Check", "cash": "Cash", "ach": "ACH / Bank Transfer", "card": "Card", "money_order": "Money Order",
        "stripe": "Online card payment", "cash_or_check": "Cash or check", "other": "Other",
    },
    "paid_item": {
        "bill": "Bill", "permit": "Permit", "reservation": "Facility reservation", "program_registration": "Program registration",
        "spot_order": "Spot reservation",
    },
    "notice_category": {"news": "City News", "public_notice": "Public Notice", "bid": "Bid / RFP", "job": "Job Opening"},
    "form_response_status": {"new": "New", "reviewed": "Reviewed", "archived": "Archived"},
    "complaint_status": {
        "submitted": "Submitted", "investigating": "Investigating", "informal_resolution": "Informal Resolution",
        "notice_of_violation": "Notice of Violation", "hearing_requested": "Hearing Requested",
        "council_review": "Council / Board Review", "resolved": "Resolved", "dismissed": "Dismissed / No Violation",
    },
    "enforcement_stage": {
        "intake": "Intake / Triage", "courtesy_warning": "Courtesy Warning", "formal_nov": "Formal Notice of Violation",
        "reinspection": "Reinspection Pending / Follow-Up", "citation": "Administrative Citation / Fine",
        "abatement": "Hearing / City Abatement", "closed": "Closed / In Compliance",
    },
    "complaint_document": {
        "investigation_report": "Investigation Report", "notice_of_violation": "Notice of Violation", "evidence": "Evidence / Photo",
        "correspondence": "Correspondence", "other": "Other",
    },
    "reinspection_outcome": {
        "scheduled": "Scheduled Reinspection", "in_compliance": "In Compliance", "non_compliant": "Still Non-Compliant",
        "extended": "Deadline Extended",
    },
    "intake_channel": {"oral": "Oral (Phone / In-Person)", "written": "Written", "anonymous": "Anonymous"},
    "work_order_status": {
        "open": "Open", "assigned": "Assigned", "in_progress": "In Progress", "completed": "Completed", "cancelled": "Cancelled",
    },
    "work_order_priority": {"low": "Low", "normal": "Normal", "high": "High", "urgent": "Urgent", "emergency": "Emergency"},
    "asset_status": {
        "operational": "Operational", "needs_maintenance": "Needs Maintenance", "out_of_service": "Out of Service", "retired": "Retired",
    },
    "asset_condition": {"excellent": "Excellent", "good": "Good", "fair": "Fair", "poor": "Poor", "critical": "Critical"},
    "record_status": {
        "active": "Active", "pending": "Pending", "expired": "Expired", "archived": "Archived", "superseded": "Superseded",
    },
    "records_request_status": {
        "submitted": "Submitted", "in_review": "In Review", "ready": "Ready for Pickup", "fulfilled": "Fulfilled", "denied": "Denied / Exempt",
    },
    "reservation_status": {
        "unconfirmed": "Waiting for Email Confirmation", "pending": "Pending", "approved": "Approved", "declined": "Declined",
        "cancelled": "Cancelled",
    },
    "program_status": {"open": "Open", "closed": "Closed", "cancelled": "Cancelled"},
    "registration_status": {
        "confirmed": "Confirmed", "waitlisted": "Waitlisted", "cancelled": "Cancelled", "declined": "Declined",
    },
    "spot_status": {
        "held": "Held", "awaiting_payment": "Awaiting Payment", "confirmed": "Confirmed", "expired": "Expired", "cancelled": "Cancelled",
    },
    "permit_status": {
        "draft": "Draft", "submitted": "Submitted", "under_review": "Under Review", "needs_info": "Needs Info", "approved": "Approved",
        "issued": "Issued", "denied": "Denied", "closed": "Closed", "revoked": "Revoked", "withdrawn": "Withdrawn", "expired": "Expired",
        "cancelled": "Cancelled",
    },
    "review_step_status": {
        "pending": "Pending", "in_progress": "In Progress", "approved": "Approved", "revisions_required": "Revisions Required",
        "na": "Not Applicable",
    },
    "permit_link": {
        "enabled_by": "Requires Prerequisite Permit", "enables": "Enables Follow-Up Permit", "related": "Related Project Permit",
    },
    "contractor_standing": {
        "registered": "Registered", "pending": "Pending review", "not_registered": "Not registered", "owner": "Owner doing the work",
    },
    "as_built_status": {
        "not_required": "Not Required", "pending_submission": "Pending Submission", "under_review": "Under Review", "approved": "Approved",
        "revision_requested": "Revision Requested",
    },
    "as_built_approver": {
        "city_engineer": "City Engineer", "building_inspector": "Building Inspector", "zoning_admin": "Zoning Admin", "clerk": "Clerk",
    },
    "agency_approval": {"awaited": "Not Received", "received": "Received", "expired": "Expired", "not_required": "Not Required"},
    "condition_kind": {"condition": "Condition of Approval", "recording": "Document to Record with the County"},
    "condition_state": {"open": "Not Met", "met": "Met", "continuing": "Continuing"},
    "hold_step": {"issued": "Before the permit is issued", "closed": "Before the permit is closed", "none": "Never holds the permit"},
    "inspection_result": {
        "scheduled": "Scheduled", "passed": "Passed", "partial": "Passed in Part", "failed": "Failed", "cancelled": "Cancelled",
    },
    "checklist_result": {"pending": "Pending", "pass": "Pass", "fail": "Fail", "na": "N/A"},
    "fee_entry": {
        "fee": "Fee Assessed", "payment": "Payment Received", "refund": "Refund / Correction", "escrow_deposit": "Escrow Deposit",
        "escrow_refund": "Escrow Refund / Release", "escrow_charge": "Consultant Cost Charged to Escrow",
        "waiver": "Fee Waiver / Credit", "adjustment": "Adjustment",
    },
    "fee_category": {
        "base_permit": "Base Permit", "state_surcharge": "State Surcharge", "admin": "Admin", "planner": "Planner", "engineer": "Engineer",
        "consultant": "Consultant", "other": "Other",
    },
    "survey_type": {
        "boundary": "Boundary", "topographic": "Topographic", "as_built": "As-Built", "wetland_shoreland": "Wetland / Shoreland",
        "other": "Other",
    },
    "contractor_status": {
        "active": "Active", "pending": "Pending", "suspended": "Suspended", "expired": "Expired", "revoked": "Revoked",
    },
    "compliance_status": _COMPLIANCE,
    "compliance_result": {"pending": "Pending", "passed": "Passed", "conditional": "Conditional", "failed": "Failed"},
    "mail_status": {
        "sending": "Sending", "mailed": "Mailed", "in_transit": "In Transit", "delivered": "Delivered", "returned": "Returned",
        "failed": "Failed", "canceled": "Canceled",
    },
    "utility_account_status": {"active": "Active", "pending": "Pending", "closed": "Closed"},
    "speaker_stance": {"neutral": "Neutral / Informational", "in_favor": "In Favor", "opposed": "Opposed"},
    "speaker_status": {
        "waiting": "Waiting", "speaking": "Speaking", "completed": "Completed", "skipped": "Skipped", "cancelled": "Cancelled",
    },
    "agenda_document": {
        "resolution": "Resolution", "ordinance": "Ordinance", "proclamation": "Proclamation", "memo": "Memo",
    },
    "council_submission_status": {"pending": "Pending", "accepted": "Accepted", "declined": "Declined"},
    "todo_status": {"open": "Open", "in_progress": "In Progress", "done": "Done"},
    # Other lines of an agenda's log are sentences already.
    "agenda_log": {
        "created": "Created", "cloned": "Cloned", "details_amended": "Details changed after publishing",
        "item_amended": "Item changed after publishing", "minutes_updated": "Minutes changed", "scheduled_publish": "Published on schedule",
        "item_adopted_to_code": "Item added to the City Code", "item_archived_to_records": "Item filed in the public records",
        "packet_uploaded": "Packet uploaded", "packet_reverted": "Uploaded packet removed",
        "meeting_cancelled": "Meeting cancelled", "meeting_uncancelled": "Cancellation taken back",
        "late_item_added": "Item added after publishing", "late_file_added": "File added after publishing",
        "late_file_removed": "File removed after publishing",
        "minutes_uploaded": "Minutes uploaded", "minutes_reverted": "Uploaded minutes removed",
        "past_file_added": "File of a past meeting added", "scan_read": "Scan read", "scan_unread": "Scan not read",
    },
    "agenda_comment_status": {"approved": "Approved", "hidden": "Hidden"},
    "blog_comment_status": {"pending": "Pending", "approved": "Approved", "rejected": "Rejected"},
    "document_request_status": {"open": "Open", "in_progress": "In Progress", "fulfilled": "Fulfilled", "declined": "Declined"},
    "vote_needed": {
        "two_thirds_voting": "Two-thirds of those voting", "majority_members": "A majority of all members",
        "two_thirds_members": "Two-thirds of all members", "three_fourths_members": "Three-fourths of all members",
        "four_fifths_members": "Four-fifths of all members",
    },
    "post_state": {"published": "Published", "draft": "Draft", "scheduled": "Scheduled", "expired": "Expired"},
    "publication": {"published": "Published", "hidden": "Hidden"},
    "compliance_due": {
        "overdue": "Overdue", "due_soon": "Due Soon", "ok": "Up to Date", "unscheduled": "Not Scheduled", **_COMPLIANCE,
    },
}

# How staff can say that something was paid. "stripe" is written only by online checkout.
PAID_BY = tuple(code for code in WORDS["payment_method"] if code != "stripe")


def words_for(kind: str, code: object) -> str:
    """What a stored code of this kind is called, as on a badge or in a table. A code nobody listed is at least readable."""
    text = str(code or "")
    return WORDS[kind].get(text) or (text[:1].upper() + text[1:]).replace("_", " ")


def in_sentence(kind: str, code: object) -> str:
    """The same words in the middle of a sentence: "in progress", but "ACH" stays as it is."""
    return " ".join(word if word.isupper() and len(word) > 1 else word.lower() for word in words_for(kind, code).split(" "))


def sentence_start(text: str) -> str:
    return text[:1].upper() + text[1:]


def counted(count: int, one: str, many: str = "") -> str:
    """How many there are: "1 bill", "1,200 bills". Give `many` when it is more than an "s" at the end: ("page has", "pages have")."""
    return f"{count:,} {one if count == 1 else many or f'{one}s'}"


if __name__ == "__main__":  # harmless: a developer runs it by hand, and a rule test compares the file it writes
    print(json.dumps(WORDS, indent=2, ensure_ascii=False))

# The kinds that a module's own list may name; "" is for a line with no status.
ListedStatusKind = Literal[
    "", "complaint_status", "permit_status", "records_request_status", "registration_status", "reservation_status", "spot_status",
    "work_order_status",
]
