---
slug: review-a-permit
title: Review and issue a permit
category: Permits & Licensing
audience: staff
type: howto
sort_order: 420
routes: [permits-review]
---

Take an application from submitted to issued, and later close it. You can also ask for changes, deny it or revoke it.

## Who can do this

Staff with the **Review Permits & Manage Permit Catalog** permission.

## Before you start

The application has been submitted. To enter one for someone at the counter, select **+ Add Permit** in the queue. The form opens in the staff menu, and submitting it opens the new permit. An unfinished one saved with **Save Draft** is kept under **My Permits**. Without **My Permits** in your account, there is no **Save Draft** here.

## Steps

1. Open [**Permit Review Queue**](/app/permits-review) and select **Manage** on the permit. **Decide By** in the list is the last day for the city to decide, if the permit has a deadline. To see those permits with the soonest first, set **Status** to **Has a Decision Deadline**.
2. Check **Overview & Review**, **Documents** and **Planning & Zoning**. To fix a typing mistake, select **Edit Details**, then **Save Details**. A new phone number or **Estimated Value** must be one the city can use, such as $15,000; older entries stay as they are until you change them.
   - **Accessibility warning** beside a document means that some people could not read it. Open the warning to see why, and ask for a corrected file if it matters. No upload is refused for this.
3. To assign it, select **Request Review**, pick one or more staff members, add a message if you like and select **Send & Notify**. A permit that is closed, denied or otherwise finished has no **Request Review**. You can also add steps under **Workflow & Messages** with **Add Step**.
4. When a review step is done, select **Approve This Step** in the **Next step** box, or set the step's status in the workflow table.
5. If something is wrong, select **Ask Applicant for Changes** (or **Revisions Required** on a step), say what must change and select **Send Request**. The permit becomes **Needs Info**. To go on without waiting for the applicant, select **Resume Review**.
6. When the review is finished, select **Approve Application** or **Approve and Request Payment**. Anything still in the way, such as a missing required document, is listed in the box with a button that opens the tab where you settle it. You can go on without it only by giving a reason.
7. When money is due, record it first under **Fees & Escrow**. The permit shows as paid once the recorded payments cover the fee. See [Record permit payments, fees and escrow](permit-payments-and-fees.md).
8. Select **Issue Permit**.
9. To deny instead, select **Deny Application** in the **Next step** box, explain why and select **Deny Application** again. The applicant is emailed your reason.
10. Applicants can withdraw their own application until the permit is issued, and you are told. When one asks you to do it, open **More details (status, fee, dates)**, set **Status** to **Withdrawn** and select **Save Review**. You are asked first, as for **Denied**: the applicant is emailed, and scheduled inspections are cancelled. Money already recorded stays on the permit, and the city no longer asks for the rest. A **Denied** application cannot be withdrawn.
11. After the permit is issued, the **Next step** box says when an inspection waits to be confirmed or has no result, and when an as-built drawing waits for a decision.
12. To close a finished permit, select **Mark Permit Closed**, shown when every inspection has passed, a final one included. Otherwise select **Close Permit** in the **Next step** box. If an inspection did not pass, is still to be made or was cancelled and not done again, or no final inspection is recorded, you are told and must confirm it. If the permit never had an inspection, you are told so, and can still close it.

To correct a status, the fee, the payment status or a date, open **More details (status, fee, dates)** on **Overview & Review**, change it and select **Save Review**. You are asked about an expiration date that has passed or is more than 10 years away.

### Keep the deadline to decide

A permit has a deadline when its category does, or when you give it one. It is at the top of the permit until the city approves or denies it.

1. Under **Decide by**, enter the **Day the application was complete** and select **Save Complete Date**. Until then the days count from the day the application was submitted, which gives the earlier deadline. To correct the day later, open **Planning & Zoning**.
2. To give this permit its own number of days, select **Change Deadline**. If it has no deadline yet, open **Planning & Zoning** yourself. There, fill in **Days to Decide on This Permit** and **Total Days if Extended**. Blank means the days of its category, and 0 means no deadline.
3. To extend it, send the applicant your notice first. Then check **Extension Notice Sent**, enter the **Extension Notice Date** and select **Save Planning & Zoning**. A notice sent after the deadline is refused.

You are warned in Action Items and in the daily digest before the deadline. The digest counts deadlines that are 14 days away or less. For Action Items, an administrator sets how many days before under [**SLA & Escalations**](/app/sla-rules). DocketHall counts the days; whether a law applies to this permit, and what the notice must say, is for the city to decide.

### Track the approvals of other agencies

Some projects also need the approval of another agency, such as a watershed district or the state. The permit is held until every required one is in.

1. Open **Approvals & Conditions**. Under **Agency**, pick a name or type one. Leave **Required before the permit is issued** checked if the permit must wait for it, and select **Add Agency**.
2. When the approval arrives, select **Edit** beside the agency. Enter the day under **Received**, the **Agency Permit Number** and, if there is one, the day it **Expires**. Select **Save Approval**.
3. Add the approval itself under **Documents**.

An approval counts through the day it expires. After that the permit waits for a new one, unless it is already issued. The applicant sees the same list, and **What happens next** names the agencies still awaited. To choose which names are offered, see [Set up permit types, fees and required documents](set-up-permit-types.md).

### Keep the conditions of a permit

List each condition of the approval on its own, so that the permit waits for it. A document that must be recorded with the county, such as a resolution or a deed restriction, goes on the same list.

1. Open **Approvals & Conditions**. Under **Kind**, choose **Condition of Approval** or **Document to Record with the County**.
2. Enter the words under **Condition** or **Document**. Under **Needed**, choose **Before the permit is issued** or **Before the permit is closed**. For a rule that goes on, such as hours of work, choose **Never holds the permit**. Select **Add Condition**.
3. When a condition is met, select **Edit** beside it, enter the day under **Met On** and select **Save Condition**. For a recorded document, enter both **Recorded On** and **Document Number**.

The applicant sees the list, and **What happens next** says what is still to be met. The permit PDF prints it. The text under **Conditions of Approval / Findings** in **Planning & Zoning** goes with the planning case and holds nothing. A renewal starts without the conditions of the permit before it.

### Decide whether a project needs an as-built drawing

Some categories ask for an as-built drawing only when the project meets one of the city's criteria. The permit is held until you decide.

1. Open **Approvals & Conditions** and find **As-Built Drawing**.
2. Check each one that the project meets, or none, and select **Save As-Built Decision**.

With one or more checked, the applicant is asked for the drawing once the permit is issued, and the permit is not closed before it is approved. With none, no drawing is needed. You can change the decision until the permit is closed, but not to none once the drawing is approved.

### Print hearing letters for neighbors

1. Open **Planning & Zoning** and enter the **Public Hearing Date**, **Hearing Time** and **Hearing Place**.
2. Under **Send Written Comments To**, enter an address or email. Leave it blank to use the city's office address.
3. Add each neighbor under **Abutting Property Owners** with **+ Add Neighbor**.
4. Select **Save Planning & Zoning**, then **Download Neighbor Notice Letters PDF**. Letters are not printed until the date, time and place are saved. A hearing date that has passed cannot be saved, and letters are not printed for one.

### Revoke a permit

Only an **Approved** or **Issued** permit can be revoked.

1. Open the permit. Under **More permit actions**, select **Revoke Permit**.
2. Read what will happen and fill in **Reason**. The applicant reads it, so write it for them. It is never shown to the public, who see only that the permit is revoked.
3. Select **Revoke Permit**.

The applicant is emailed the reason and sees it on the permit. It also goes in the permit's activity log and the audit log. Scheduled inspections are cancelled and no new one can be scheduled. An open bill to renew the license is waived, and so is the bill for the license that a revoked renewal renewed. Only staff can renew that license afterward. Money already received stays recorded, and refunds can still be recorded. A balance left on the permit is not paid online.

A renewal of the permit that is not yet approved or issued is denied at the same time. Its holder is emailed that the license it renews was revoked, and its scheduled inspections are cancelled. Money recorded on the renewal stays there: record a refund if the city gives it back. A renewal that is already **Approved** or **Issued** is left as it is, so revoke it too if it should not stand.

A permit that came with a purchase, such as a reserved spot, has no **Revoke Permit**: cancel the purchase, and the permit is revoked with it.

### Reinstate a permit that was revoked in error

1. Open the permit. Under **More permit actions**, select **Reinstate Permit**.
2. Fill in **Reason**. Only staff read it.
3. Select **Reinstate Permit**.

The permit goes back to **Approved** or **Issued**, as it was, and the bills that the revocation waived are opened again. A reopened bill keeps its due date. Cancelled inspections stay cancelled, so schedule them again. A renewal that the revocation denied stays **Denied**: the license is due for renewal again, and can be renewed anew. The applicant is emailed that the revocation is withdrawn. A permit that followed a cancelled purchase, or was imported as revoked, has no **Reinstate Permit**.

If the contractor is not registered, you can do this beside the contractor, until the permit is issued:

- Select **Link** beside a registration with the same license or name. Check first that it is the same company.
- Select **Register This Contractor** to start a registration from what was typed. It waits for review on [**Contractors & Licenses**](/app/contractors). You need permission to manage contractors.
- Select **Email an Invitation**, enter the contractor's email and select **Send Invitation**. The contractor then registers online.

## What happens next

- The applicant is emailed when the status changes. If nobody can be emailed, the **Next step** box says so: tell the applicant yourself. An address that an applicant typed is used only once they have confirmed the email address of their account. A request for changes or a denial includes your notes. An approval includes them too, unless they are a request for changes that has been answered.
- Once the application is sent back or moves on from **Needs Info**, the request for changes is taken off the permit. Its words stay in the permit's activity log.
- The permit PDF shows the expiration date, if there is one. An approval includes how to pay, when a fee is due.
- A colleague you send it to is emailed a link. A **Submitted** permit moves to **Under Review**.
- Approving a step starts the next one and emails its assignee.
- Issuing sets the expiration date, if the category has an automatic one, and asks for an as-built drawing if the permit needs one.
- Under **More permit actions** you can open the receipt and, once issued or closed, the certificate: **Certificate of Occupancy PDF** for items marked **Gives occupancy certificate** in the catalog, and **Certificate of Completion PDF** for the others. **Permit PDF** is beside it.
- If documents are missing or money is unpaid, the notice above the tabs says so.
- If an inspection failed, is missing, or was cancelled and not done again, you must give a reason before the certificate is issued. After a permit is reinstated, that includes the inspections its revocation cancelled. The certificate then lists the results and does not say that the work passed. Your name and reason go in the audit log. The applicant can then download the same certificate. If an inspection fails after that, the certificate is no longer offered until you give a reason again. Before that, the applicant is offered it only if every inspection has passed. If the city turns off **Permit Inspections**, there are no certificates of occupancy.
- What an applicant writes when asking for an inspection starts with **From the applicant:** and is not printed on the certificate.
- Certificates of occupancy and hearing letters end with how to get another format. The words come from the accessibility contact in [**PDF Accessibility**](/app/pdf-accessibility). Until that has a phone number or email, they give City Hall's phone number, and are left out if there is none.
- The QR code on a printed permit opens a public page with its number, address and status now.
- For an as-built drawing, the approver selects **Approve As-Built** or **Request Revisions**. Only the approver set for the category, or an administrator, is offered these, and there is no **Approve As-Built** until a drawing has been uploaded. The note with a request for revisions shows on the permit, where the applicant can read it, until a new drawing arrives.

## How to undo it

Under **More details (status, fee, dates)**, set **Status** back and select **Save Review**. To undo a revocation, reinstate the permit as above. Email already sent cannot be recalled. **Remove** takes an agency or a condition off the permit, after a question. **Delete Permit** removes the permit with its documents, fees and history for good; to keep the record, use **Withdrawn** or **Closed**. A permit with a payment, refund or escrow on record cannot be deleted.

## If something goes wrong

- "Approve permit … anyway?", "Issue permit … anyway?" or "Close permit … anyway?": the question lists everything in the way. A missing required document or an unfinished review step holds an approval. A prerequisite permit, the required approvals of other agencies, conditions to be met first, an open decision about the as-built drawing, escrow and contractor compliance also hold the issue. An unpaid balance, conditions not met and unfinished inspections hold the closing. Settle them, or give a reason and go on. Staff can read the reason in the permit's activity log and the audit log; applicants cannot. Issuing the permit later asks again.
- "Use these dates on permit …?": a date is possible but unlikely, such as a hearing after the deadline to decide. Check it, then go on or cancel.
- "The deadline was …, and a notice sent after it extends nothing.": check the date of the notice. If the applicant agreed to more time, enter this permit's own number of days.
- The default step, **Staff Review & Approval**, holds nothing until it is assigned to somebody. Other steps do until they are finished.
- "Waiting on approved As-Built drawing.": it must be approved before closing.
- "This permit is revoked. Its status changes only when it is reinstated, with a reason.": see above.
- "Another renewal (…) of the same permit stands": a newer renewal was started after the revocation, so the old one cannot be reinstated.
- A colleague is not in the list: only staff who can manage permits can review, watch or be assigned one. An administrator gives them the permission **Review Permits & Manage Permit Catalog** under [**Users**](/app/users).

## Related

- [Record permit payments, fees and escrow](permit-payments-and-fees.md)
- [Inspect in the field, including offline](inspect-in-the-field.md)
- [Apply for a permit](apply-for-a-permit.md)
