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

The application has been submitted. To enter one for someone at the counter, select **+ Add Permit** in the queue. The form opens in the staff menu, and submitting it opens the new permit. An unfinished one saved with **Save Draft** is kept under **My Permits**.

## Steps

1. Open [**Permit Review Queue**](/app/permits-review) and select **Manage** on the permit.
2. Check **Overview & Review**, **Documents** and **Planning & Zoning**. To fix a typing mistake, select **Edit Details**, then **Save Details**. A new phone number or **Estimated Value** must be one the city can use, such as $15,000; older entries stay as they are until you change them.
   - **Accessibility warning** beside a document means that some people could not read it. Open the warning to see why, and ask for a corrected file if it matters. No upload is refused for this.
3. To assign it, select **Request Review**, pick one or more staff members, add a message if you like and select **Send & Notify**. A permit that is closed, denied or otherwise finished has no **Request Review**. You can also add steps under **Workflow & Messages** with **Add Step**.
4. When a review step is done, select **Approve This Step** in the **Next step** box, or set the step's status in the workflow table.
5. If something is wrong, select **Ask Applicant for Changes** (or **Revisions Required** on a step), say what must change and select **Send Request**. The permit becomes **Needs Info**.
6. When the review is finished, select **Approve Application** or **Approve and Request Payment**. Neither is offered while a required document is missing.
7. When money is due, record it first under **Fees & Escrow**. The permit shows as paid once the recorded payments cover the fee. See [Record permit payments, fees and escrow](permit-payments-and-fees.md).
8. Select **Issue Permit**.
9. To deny instead, set **Status** to **Denied** on **Overview & Review**, explain why in **Review Notes (visible to applicant)**, which a denial requires, and select **Save Review**.
10. When an applicant asks to withdraw, set **Status** to **Withdrawn** and select **Save Review**. Its scheduled inspections are cancelled. Money already recorded stays on the permit, and the city no longer asks for the rest. A **Denied** application cannot be withdrawn.
11. To close a finished permit, select **Mark Permit Closed**, shown when every inspection has passed. Otherwise set **Status** to **Closed** and select **Save Review**. If an inspection did not pass, is still to be made or was cancelled and not done again, or no final inspection is recorded, you are told and must confirm it. If the permit never had an inspection, you are told so, and can still close it.

### Print hearing letters for neighbors

1. Open **Planning & Zoning** and enter the **Public Hearing Date**, **Hearing Time** and **Hearing Place**.
2. Under **Send Written Comments To**, enter an address or email. Leave it blank to use the city's office address.
3. Add each neighbor under **Abutting Property Owners** with **+ Add Neighbor**.
4. Select **Save Planning & Zoning**, then **Download Neighbor Notice Letters PDF**. Letters are not printed until the date, time and place are saved. A hearing date that has passed cannot be saved, and letters are not printed for one.

### Revoke a permit

Only an **Approved** or **Issued** permit can be revoked.

1. Open the permit. Under **More permit actions**, select **Revoke Permit**.
2. Fill in **Reason for Revocation**. The applicant reads it, so write it for them. It is never shown to the public, who see only that the permit is revoked.
3. Select **Revoke Permit**.

The applicant is emailed the reason and sees it on the permit. It also goes in the permit's activity log and the audit log. Scheduled inspections are cancelled and no new one can be scheduled. An open bill to renew the license is waived, and so is the bill for the license that a revoked renewal renewed. Only staff can renew that license afterward. Money already received stays recorded, and refunds can still be recorded. A balance left on the permit is not paid online.

A renewal of the permit that is not yet approved or issued is denied at the same time. Its holder is emailed that the license it renews was revoked, and its scheduled inspections are cancelled. Money recorded on the renewal stays there: record a refund if the city gives it back. A renewal that is already **Approved** or **Issued** is left as it is, so revoke it too if it should not stand.

A permit that came with a purchase, such as a reserved spot, has no **Revoke Permit**: cancel the purchase, and the permit is revoked with it.

### Reinstate a permit that was revoked in error

1. Open the permit. Under **More permit actions**, select **Reinstate Permit**.
2. Fill in **Reason for Reinstatement**. Only staff read it.
3. Select **Reinstate Permit**.

The permit goes back to **Approved** or **Issued**, as it was, and the bills that the revocation waived are opened again. A reopened bill keeps its due date. Cancelled inspections stay cancelled, so schedule them again. A renewal that the revocation denied stays **Denied**: the license is due for renewal again, and can be renewed anew. The applicant is emailed that the revocation is withdrawn. A permit that followed a cancelled purchase, or was imported as revoked, has no **Reinstate Permit**.

## What happens next

- The applicant is emailed when the status changes. A request for changes or a denial includes your notes. An approval includes them too, unless they are a request for changes that has been answered.
- Once the application is sent back or moves on from **Needs Info**, the request for changes is taken off the permit. Its words stay in the permit's activity log.
- The permit PDF shows the expiration date, if there is one. An approval includes how to pay, when a fee is due.
- A colleague you send it to is emailed a link. A **Submitted** permit moves to **Under Review**.
- Approving a step starts the next one and emails its assignee.
- Issuing sets the expiration date, if the category has an automatic one, and asks for an as-built drawing if the category requires it.
- Under **More permit actions** you can open the receipt and, once issued or closed, the certificate: **Certificate of Occupancy PDF** for items marked **Gives occupancy certificate** in the catalog, and **Certificate of Completion PDF** for the others. **Permit PDF** is beside it.
- If documents are missing or money is unpaid, you are told before the certificate opens.
- If an inspection failed, is missing, or was cancelled and not done again, you must give a reason before the certificate is issued. After a permit is reinstated, that includes the inspections its revocation cancelled. The certificate then lists the results and does not say that the work passed. Your name and reason go in the audit log. The applicant can then download the same certificate. If an inspection fails after that, the certificate is no longer offered until you give a reason again. Before that, the applicant is offered it only if every inspection has passed. If the city turns off **Permit Inspections**, there are no certificates of occupancy.
- What an applicant writes when asking for an inspection starts with **From the applicant:** and is not printed on the certificate.
- Certificates of occupancy and hearing letters end with how to get another format. The words come from the accessibility contact in [**PDF Accessibility**](/app/pdf-accessibility). Until that has a phone number or email, they give City Hall's phone number, and are left out if there is none.
- The QR code on a printed permit opens a public page with its number, address and status now.
- For an as-built drawing, the approver selects **Approve As-Built** or **Request Revisions**. Only the approver set for the category, or an administrator, is offered these, and there is no **Approve As-Built** until a drawing has been uploaded. The note with a request for revisions shows on the permit, where the applicant can read it, until a new drawing arrives.

## How to undo it

Set **Status** back and select **Save Review**. To undo a revocation, reinstate the permit as above. Email already sent cannot be recalled. **Delete Permit** removes the permit with its documents, fees and history for good; to keep the record, use **Withdrawn** or **Closed**. A permit with a payment, refund or escrow on record cannot be deleted.

## If something goes wrong

- **Issuance Readiness Check** lists what is in the way: a missing required document, a prerequisite permit, contractor compliance, an unpaid fee, escrow or unfinished steps. Fix it, or check **Override readiness & compliance checks and issue anyway** if you have authority to. When a missing document, a prerequisite permit, contractor compliance or escrow holds the permit, you must also fill in **Reason for Override**. Staff can read it in the permit's activity log and the audit log. If money was unpaid when you issued it, the amount is logged with your reason. Applicants cannot.
- **Approval Readiness Check** lists the required documents still missing. Add them under **Documents**, or check **Override readiness checks and approve anyway** and fill in **Reason for Override**. Issuing the permit later asks again.
- "Balance due of $… remains unpaid": record the payment, or check **Override unpaid balance and close permit anyway**.
- **Unfinished Inspections** lists what is open when you close a permit: finish the inspections, or check **Override inspections and close permit anyway**. The override goes in the audit log.
- "Waiting on approved As-Built drawing.": it must be approved before closing.
- "This permit is revoked. Its status changes only when it is reinstated, with a reason.": see above.
- "Another renewal (…) of the same permit stands": a newer renewal was started after the revocation, so the old one cannot be reinstated.
- A colleague cannot open the permit: the **Missing Permit Permission** warning means an administrator must give them access.

## Related

- [Record permit payments, fees and escrow](permit-payments-and-fees.md)
- [Inspect in the field, including offline](inspect-in-the-field.md)
- [Apply for a permit](apply-for-a-permit.md)
