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

"""Telling a customer that a bill has been issued to them."""
"""What an applicant is told about each status of a permit: a headline, a plain sentence and what to do next."""

_NOTHING_TO_DO = "You do not need to do anything now. We will email you when its status changes."
_ASK = "Contact City Hall if you have questions."

# status: (headline, what follows "Your permit application PRM-1 (1 Main St)", what to do next)
_NEWS = {
    "draft": ("Not Sent In", "is a draft again.", "Open it under My Permits, finish it and submit it."),
    "submitted": ("Waiting for Review", "is waiting for review.", _NOTHING_TO_DO),
    "under_review": ("Under Review", "is being reviewed by city staff.", _NOTHING_TO_DO),
    "needs_info": (
        "Changes Needed", "needs changes before the city can continue.",
        "Open the application under My Permits to correct it, add documents and send it back.",
    ),
    "approved": ("Approved", "was approved.", "The permit is not issued yet. We will email you when it is."),
    "issued": ("Issued", "was approved, and the permit is issued.", ""),  # the lines about an issued permit follow
    "denied": ("Denied", "was denied.", _ASK),
    "closed": ("Closed", "is closed.", f"You do not need to do anything more. {_ASK}"),
    "withdrawn": ("Withdrawn", "was withdrawn, and the city will not review it.", "To go ahead later, submit a new application."),
    "revoked": ("Revoked", "was approved before, but the city has revoked the permit.", _ASK),
    "expired": ("Expired", "has expired.", _ASK),
    "cancelled": ("Cancelled", "was cancelled.", _ASK),
}


def status_news(status: str, previous: str, which: str, step: str = "") -> tuple[str, str, str]:
    """The headline, what happened and what to do next. `which` is the permit's number and address.

    `step` is the review step that asked for changes, if one did.
    """
    headline, happened, next_step = _NEWS[status]
    if previous == "revoked":
        return "Reinstated", f"The city has withdrawn the revocation of your permit {which}. It is {status} again.", next_step
    if step:
        return "Revisions Required", f"Your permit application {which} requires revisions on step '{step}' before review can continue.", next_step
    return headline, f"Your permit application {which} {happened}", next_step
