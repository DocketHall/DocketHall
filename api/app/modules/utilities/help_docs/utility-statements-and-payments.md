---
slug: utility-statements-and-payments
title: Find utility statements and record payments
category: Utilities & Citations
audience: staff
type: howto
sort_order: 650
routes: [utilities-manage/ledger]
---

Look up utility bills, print them, and record payments, refunds and waivers.

## Who can do this

Staff with the **Manage Utility Accounts & Billing Statements** permission. The utility billing module must be turned on under [**Manage Modules**](/app/modules).

## Before you start

Have the bill reference number, account number, name or address.

## Steps

1. Open [**Statements & Ledger**](/app/utilities-manage/ledger).
2. Type in the search box, or filter by status.
3. Select **PDF** to open a statement. While the bill is open, it is in the menu at the end of the row.
4. To take a payment, select **Record Payment**. Enter **Payment Amount**, **Method** and, if you have one, **Check # or Receipt Reference (optional)**. Then select **Record Payment** again.
5. For other changes, open the menu at the end of the row:

- **Mark Paid**: records the remaining balance as paid by cash or check.
- **Refund**: records money you gave back. Choose **Also cancel this bill (nothing more is owed)** for a full refund that should not be owed again.
- **Waive**: only for a bill on which nothing has been paid. Cancels the bill's own charges. An earlier bill that rolled over into it is open again with what is owed on it, and the question names it. The customer is emailed, if they have an address on file and were already emailed the bill.
- **Reopen**: makes a paid, waived or refunded bill owed again. A reason is required.
- **Delete**: only for an unpaid bill with no payments. Earlier bills that rolled over into it are open again.

If a yellow box titled **Online Payments Needing Attention** appears, select **Resolve** on each payment. Apply it to a bill, or refund it in Stripe and record that here.

If a box titled **Disputed and Refunded Payments** appears, the payer disputed a charge with their card company, or someone refunded a payment in Stripe. The bill is not changed:

1. Answer a dispute in Stripe. If the money went back, use **Refund** on the bill to record it.
2. For a permit or reservation, decide whether it still stands.
3. Select **Mark Handled** and write what you did.

## What happens next

- The status and the account balance update at once.
- The ledger records who took the payment.
- When you record a payment, the customer is emailed a receipt, if the bill has an email address.
- If a payment is more than what is owed, you are asked first, and the rest becomes credit on the bill's utility account.
- Recording a refund does not send money back. Return it yourself, or through your payment provider. For a card payment, refund it in Stripe.
- A statement that comes to $0.00 shows as paid. **Record Payment** still works on it once: you are asked first, and all of the payment becomes credit on the account.

## How to undo it

Use **Refund** to reverse a payment, or **Reopen** to make a bill owed again. A deleted bill cannot be restored.

## If something goes wrong

- No **Record Payment** button: the bill is not open. Check its status.
- A bill says **Rolled over to next statement**: record the payment on the newest statement.
- "This bill was paid online. Record a refund instead of reopening it.": use **Refund**.
- A bill certified to property tax cannot be refunded here.

## Related

- [Bill utility customers from meter readings](bill-utility-customers.md)
- [Apply utility late fees and prepare the tax roll](utility-late-fees-and-tax-roll.md)
