---
slug: issue-a-citation
title: Issue a citation and use the ledger
category: Utilities & Citations
audience: staff
type: howto
sort_order: 660
routes: [citations-manage, citations-manage/create]
---

Create a parking or code citation that can be paid online, and follow it until it is closed.

## Who can do this

Staff with the **Issue & Manage Municipal Citations** permission. The citations module must be turned on under [**Manage Modules**](/app/modules).

## Before you start

- Know the violation, the amount and the due date your city sets.
- Have the person's name and address, and email if you have it.

## Steps

1. Open [**Issue Citation**](/app/citations-manage/create).
2. Leave **Citation # (optional)** blank to have a number made.
3. Enter **Total Amount Due**, at most $1,000,000, and a **Description** of the violation. Give the **Payer Name**, the **Service / Property Address**, or both. A **Due Date** cannot be in the past. Add **Payer Email (links to My Account)**. Set **GL Account Code** if your city uses one.
4. To break down the amount, type one item per line under **Line Items** as `Label: $Amount`. The amounts must add up to the total.
5. Select **Issue Citation**. You return to the [**Citations Ledger**](/app/citations-manage).
6. Select **PDF** (in the menu at the end of the row while the bill is open) and give or mail the notice to the person. It shows the person's name, the date issued, the **Description** as the violation, and, while money is owed, how to pay and how to contest. Fill in your office address and phone in the site settings, so the notice can give them.

Later, in the ledger, select **Record Payment** to take money. The menu at the end of the row has:

- **Mark Paid**: records the remaining balance as paid by cash or check. For this and **Record Payment**, the payer is emailed a receipt, if the citation has an email address.
- **Refund**: records money you gave back. Choose **Also cancel this bill (nothing more is owed)** for a full refund that should not be owed again.
- **Waive**: cancels a citation on which nothing has been paid. The payer is emailed, if the citation has an email address.
- **Reopen**: makes a paid, waived or refunded bill owed again. A reason is required. For a citation paid online, use **Refund** instead.
- **New Bill for This Payer**: starts a new citation with the same name, email, address and GL code.
- **Delete**: only for an unpaid bill with no payments.

## What happens next

- If you gave a payer email and outgoing email is set up, issuing the citation emails it to the payer. Nothing is mailed on paper: deliver the notice yourself.
- It can be paid online if your city has online payments set up, or at city hall.
- Without a due date, late fees are never added to it.
- Citations can also be created from code enforcement cases. The person named on the case becomes the payer.

## How to undo it

**Waive** it if nothing has been paid on it, or **Delete** it if no payment was ever recorded. A deleted citation cannot be restored.

## If something goes wrong

- "Reference number ... already exists": leave the citation number blank or use another.
- "Enter an amount above zero, such as $65.00": the amount is empty or zero.
- "The line items add up to ...": correct a line or **Total Amount Due**.
- You cannot change the amount of a citation here. Delete it and issue a new one, or use [a contest review](handle-citation-contests.md) if it was contested.

## Related

- [Decide a contested citation](handle-citation-contests.md)
- [Import citations and add late fees](import-citations-and-late-fees.md)
