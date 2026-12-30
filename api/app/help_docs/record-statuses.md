---
slug: record-statuses
title: Record statuses
category: Reference
audience: staff
type: overview
sort_order: 805
routes: [agendas, permits-review, complaints-manage, citations-manage, utilities-manage/ledger, records-repo/foia]
---

What each status means and what moves a record to the next one.

## Permits

Screen: [**Permit Review Queue**](/app/permits-review).

| Status | Meaning | What happens next |
| --- | --- | --- |
| Draft | Started, not sent | The applicant submits it |
| Submitted | Waiting for staff | Starting a review step moves it to Under Review |
| Under Review | Staff are reviewing | A step that requires revisions moves it to Needs Info |
| Needs Info | Waiting for the applicant | Resubmitting returns it to Under Review |
| Approved | Approved, not yet issued | Staff issue it |
| Issued | Permit is in force | It expires by its type's rule, or is closed |
| Denied | Refused | Staff can set it back |
| Closed | Work finished | May be renewed |
| Revoked | Taken back by staff, or because its purchase was cancelled | Staff can reinstate it, with a reason |
| Withdrawn | The applicant or staff took the application back | Staff can set it back |
| Expired | Its time ran out | May be renewed |
| Cancelled | No longer in force, such as on a permit brought in from past records | None |

Approving can be held by missing required documents or an unfinished review. Issuing can be held by the same things, and also by a permit that must come first and is not approved, an unpaid escrow deposit or a failed contractor compliance check. Closing can be held by an unpaid balance or by inspections. Staff can go past any of these with a written reason, which only staff can read. The audit log and the permit's history record who did it, what was wrong and the reason.

A missing As-Built drawing also holds closing, and staff cannot go past it. Payment is tracked separately as unpaid, paid, waived or refunded.

## Complaints and code cases

Screen: [**Complaint Queue & Investigations**](/app/complaints-manage).

| Status | Meaning |
| --- | --- |
| Submitted | Newly filed |
| Investigating | Being looked into |
| Informal Resolution | Being settled without formal action |
| Notice of Violation | Formal notice sent |
| Hearing Requested | The person asked for a hearing |
| Council / Board Review | Waiting for a decision |
| Resolved | Finished |
| Dismissed / No Violation | Finished, no violation |

Staff change the status as the case moves. Staff can open a resolved or dismissed case again by changing its status. That clears how it ended, but the history keeps it. Work orders are open, assigned, in progress, completed or cancelled.

## Agendas

Screen: [**Manage Agendas**](/app/agendas). Categories are set in [**Agenda Preferences**](/app/preferences-agenda).

| Category | Meaning |
| --- | --- |
| In-Progress Agendas | Being prepared, not public |
| Finalized Agendas | Public and locked |

To publish an agenda, open it and select **Publish Agenda** on **Packet & Publish**. That moves it into the first Final category. A city with several draft categories picks one under **Agenda Category** and presses **Save**. A later change marks it **Amended**.

## Citations and bills

Screens: [**Citations Ledger**](/app/citations-manage), [**Statements & Ledger**](/app/utilities-manage/ledger) and [**License & Other Fees**](/app/license-fees).

| Status | Meaning | Allowed next |
| --- | --- | --- |
| Unpaid | Nothing paid | Record payment, waive, or delete if no payments |
| Partly paid | Part paid | Record payment or refund |
| Paid | Paid in full | Refund or reopen |
| Waived | Forgiven | Reopen |
| Refunded & cancelled | Returned and closed | Reopen |
| Rolled over to next statement | Moved to a newer bill | Pay the newer bill |
| Certified to property tax | Sent to the county for collection | No payments here |

A utility statement also asks for what the account owed before. Deleting, waiving, or refunding and cancelling one takes back only its own charges:

- The earlier statement is open again for what is still unpaid of it. A payment counts for the oldest debt first, and moves to the statement that it paid.
- An earlier balance that was on no statement, and a credit that the statement used, go back on the account.

Paying too much on a statement gives the account a credit. Refunding that payment takes the credit back. If a later statement used it already, the account owes that amount again on its next statement.

A bill paid online cannot be reopened; record a refund instead. A citation can also be contested, upheld, dismissed or waived.

## Records requests

Screen: [**FOIA / Public Records**](/app/records-repo/foia). Submitted, then in review, then ready, then fulfilled. A request can also be denied. The requester is emailed when it becomes ready, fulfilled or denied.

## Other records

| Record | Statuses |
| --- | --- |
| Reservations | Waiting for email confirmation, pending, approved, declined, cancelled |
| Program registrations | Confirmed, waitlisted, cancelled, declined |
| Spot rentals | Held, awaiting payment, confirmed, expired, cancelled |
| Contracts and documents | Active, pending, expired, archived, superseded |
| Contractors | Active, pending, suspended, expired, revoked |
| Assets | Operational, needs maintenance, out of service, retired |
| Blog comments | Pending, approved, rejected |
| Accessibility requests | Open, in progress, fulfilled, declined |
