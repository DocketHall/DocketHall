---
slug: permit-payments-and-fees
title: Record permit payments, fees and escrow
category: Permits & Licensing
audience: staff
type: howto
sort_order: 430
routes: [permits-review]
---

Keep a permit's ledger right: add charges, record money received, waive or correct fees, hold or release escrow, and charge consultants' invoices to it.

## Who can do this

Staff with the **Review Permits & Manage Permit Catalog** permission.

## Before you start

Have the amount and the check or receipt number. A denied, closed, revoked, withdrawn, expired or cancelled permit takes payments, refunds, escrow releases, consultant costs and waivers, but no new fees. Recording money does not change a permit's status. The ledger records money; it does not move it.

## Steps

1. Open [**Permit Review Queue**](/app/permits-review), select **Manage** and open **Fees & Escrow**.
2. To charge from project value or floor area, fill in the calculator and select **Calculate & Add to Ledger**. It replaces the fees already worked out from the value, after listing them and asking you to confirm. **Plan Review %** starts at 0 when the permit asks for no plans.
3. **Record Payment** beside **Next step** opens this tab with **Entry Type** already on **Payment Received** and the balance due in **Amount ($)**. If the payment was all the permit was waiting for, the message says that the permit was issued. To add one line, choose **Entry Type**, enter a **Description** and an **Amount ($)**, add the **Ref / Check #** and, for money received or returned, the **Payment Method**, and select **+ Add Fee / Entry**. The types are:
   - **Fee Assessed**: a new charge. Choose its **Category** too.
   - **Payment Received**: money taken at the counter or by mail.
   - **Fee Waiver / Credit**: an amount you forgive.
   - **Escrow Deposit**: a refundable deposit received.
   - **Consultant Cost Charged to Escrow**: an engineer's, planner's or attorney's invoice for this permit, paid from its escrow. Choose the **Category** and enter the **Invoice #** and **Invoice Date**.
   - **Escrow Refund / Release**: a deposit you gave back.
   - **Refund / Correction**: money you returned, or a payment entered by mistake.
   A **Payment Received** larger than the balance asks you to confirm with **Record overpayment**. The amount over then shows under **Balance Due**.
4. When money for one fee arrives, select **Mark Paid** on it. **Amount Paid ($)** starts at what is still owed on the fee. Choose **How It Was Paid**, enter the **Reference Number**, then select **Record Payment**. A smaller amount leaves the rest owing.
5. When a permit has only a quoted fee, the first charge you add takes its place. You are asked first, with both amounts. To charge both, add the quoted fee as a line too.
6. To change an unpaid fee, select **Adjust**, edit it and select **Save**. To forgive it, select **Waive**. Waiving, refunding and removing an entry ask you to confirm first.
7. To give the payer proof, select **Download Receipt or Fee Statement PDF**. It is titled as a fee statement until money is received, and says when a permit is partly paid.
8. Read the totals at the top. **Total Paid** is money received. An amount you forgave is under **Waived**.

## What happens next

- A fee shows as paid once nothing is owed on it, even if a waiver covered part of it. A permit shows as paid only when recorded payments cover its fees. **Payment Status** on **Overview & Review** cannot be set to **Paid** by hand. Setting it to **Waived** waives everything still owed and adds that waiver to the ledger. To charge the fee again, remove the waiver. The receipt's **Payments Received** counts only money, so a refund cannot be more than that.
- The balance updates. A new fee, added by hand or with **Calculate & Add to Ledger**, emails the applicant a payment request when there is a balance. Recording a payment emails them a receipt.
- When the estimated value of a permit priced **By Project Value** is corrected before the permit is approved, the fee is worked out again, unless staff have adjusted or waived it. If the applicant corrects the value and staff worked out the fee or entered the application, the fee stays as it is. The permit's activity log then says "Fee Kept": check whether the fee should change. A state surcharge that is already paid also stays, and the log says "Surcharge Kept" with what it would be.
- When an item lists a fee but **Charged on submission ($)** is 0, the permit is charged nothing by itself. **Next step** says so until a fee is added.
- A refund, a waiver or an escrow deposit or release emails the applicant, with the balance now due. So does correcting or removing one.
- Staff who follow permit activity are told.
- When a permit is denied, withdrawn, revoked or cancelled, the city no longer asks for what was unpaid. **Balance Due** is $0.00 and the amount is under **Not Collected**. If the applicant still pays for work already done, such as a plan review, record the payment as usual. Closing the permit instead makes the balance due again.
- A payment can issue a fixed-fee permit automatically. See [Set up permit types](set-up-permit-types.md).
- A consultant cost lowers **Escrow Held**, and the applicant is emailed. If it is more than the city holds, you are asked first. The rest is added to **Balance Due** and the applicant is emailed a payment request. It is not one of the **Fees Assessed**.
- Until the costs above escrow are paid, the certificate is not available and escrow cannot be released, and closing the permit asks for a reason. Payments count toward the fees first and then toward these costs. An **Escrow Deposit** recorded later also pays what is still unpaid of them, and the rest of it is held.
- To forgive costs above escrow, add a **Fee Waiver / Credit**.
- An invoice that arrives after a permit is finished can still be recorded. On a closed or expired permit the applicant owes what the escrow does not cover. On a denied, withdrawn, revoked or cancelled one that part is under **Not Collected**.
- While escrow is due, the permit can be issued only by giving a reason.
- Where online card payment is set up, the applicant can pay from the permit and the payment is recorded for you. This includes a closed or expired permit with a balance, but not a denied, withdrawn, revoked or cancelled one.

## How to undo it

Unpaid fees, waivers, escrow lines and consultant costs can be taken out with **Remove**. To correct a consultant cost, remove it and enter it again; this also works on a finished permit. Removing a waiver puts the fees back to unpaid unless payments cover them. A payment cannot be removed: record a **Refund / Correction**. Online card payments cannot be changed here. Recording a refund does not send money back to a card or bank; do that with your payment processor or by check. The form says so when you choose a refund.

## If something goes wrong

- "Escrow can be released once the unpaid consultant costs of $… are paid or waived.": record the payment or a waiver first.
- "Consultant costs of $… are unpaid. The certificate is available once they are paid.": the same.
- "Refund is more than the $… received": enter no more than was paid.
- "Only $… is owed on this fee": enter no more than that. Record a larger payment as **Payment Received**.
- "Only $… is owed, so no more than that can be waived": waive what is still owed. When a fee was paid in part, add a **Fee Waiver / Credit** for the rest instead of selecting **Waive** on it.
- "Cannot add or change charges on a closed permit" (or another finished status): record the money as a payment or refund, or select **Escrow Refund / Release**. A fee line cannot be added, adjusted or removed.
- "Cannot modify a paid payment ledger entry. Record a refund to correct it.": use a refund line.
- "Escrow releases would be $… more than was deposited.", or "… than is left after the consultant costs.": release no more than **Escrow Held**. A deposit that has been released cannot be removed or lowered below what was given back.

## Related

- [Review and issue a permit](review-a-permit.md)
- [Permit reports and revenue](permit-reports.md)
