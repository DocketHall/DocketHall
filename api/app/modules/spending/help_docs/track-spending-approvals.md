---
slug: track-spending-approvals
title: Track what the council approved to spend
category: Utilities & Citations
audience: staff
type: howto
sort_order: 680
routes: [spending]
---

Keep each approval to spend in one place: what it is for, the vendor, the limit, the motion or resolution it came from, and every invoice against it. You see at once what is left.

This is not accounting software. It holds no funds or budgets, pays nobody, and sends nothing to your accounting system. Enter each invoice there as you do now.

## Who can do this

- Staff with the **Manage Spending Approvals & Their Invoices** permission can add and change approvals and invoices. Give them **View Spending Approvals** too, which shows the page in the menu.
- Staff with only **View Spending Approvals** can read and export. Council members see this page too when an administrator gives them that permission. They cannot change anything.

Residents never see this page. It is off until an administrator turns on **Spending Approvals** under [**Manage Modules**](/app/modules).

## Before you start

Have the minutes or the resolution at hand, for the date, the number and the limit.

## Steps

### Add an approval

1. Open [**Spending Approvals**](/app/spending) and select **+ Add Approval**.
2. Fill in **What It Is For** and **Vendor**.
3. Enter **Date Approved** and **Motion or Resolution**, such as "Resolution 12, regular meeting".
4. Enter the **Limit**. If the council set none, check **No limit was set** instead.
5. If the council also set the most for one month or one quarter, enter **Most per Month** or **Most per Quarter**.
6. If you use them, enter **Authorization Code**, **Account Code** and **Last Day**.
7. Select **Save Approval**.

When the minutes are in DocketHall, start from **Decisions** instead: **Add Spending Approval** beside the motion fills in what it is for, the date and the motion.

### Use a yearly schedule of the council

Some councils approve the routine spending of a year at once, as a list of codes with a limit for each. Add one approval for each line: its code under **Authorization Code**, the limit of the year under **Limit**, and 31 December as **Last Day**. Next year's resolution gets approvals of its own, so that each year keeps its own total.

### Add an invoice

1. Select the approval in the list.
2. Under **Invoices**, enter **Invoice Number**, **Invoice Date** and **Amount**.
3. If the cost is recovered from a permit's escrow, enter **Permit Number**. This is only a note: charge the escrow on the permit itself.
4. Select **Add Invoice**.

You are asked first, and must write a reason, when the invoice goes past the limit, past the most for its month or quarter, or when the approval's last day has passed. The date of the invoice decides which month it counts in.

### Record a change of the limit

When the council raises or lowers the limit, do not correct the old number. Under **Limit Decisions**, enter **Date Decided**, **Motion or Resolution** and **New Limit**, and select **Record Decision**. The most per month and per quarter are filled in as they are now: clear them if the council took them away. The earlier decisions stay in the list.

### Find approvals

Use **Open**, **Near the Limit**, **Over the Limit** and **Closed** above the list. Near means that 80% or more is spent, up to exactly the limit. Near and over show open approvals only. **Export CSV** saves what the list shows.

## What happens next

- Spent, left and percent are worked out from the invoices each time.
- A reason for going past an approval is shown with the invoice and kept in the audit log.
- Nobody is emailed.

## How to undo it

- An invoice entered by mistake: select **Delete** beside it, and add it again if it was only wrong.
- A wrong limit: record another decision with the right limit, and write "Correction" with the reference.
- An approval entered by mistake: select **Delete Approval**. That works only while it has no invoices.
- When the work is done, select **Close Approval**. **Reopen Approval** opens it again.

## If something goes wrong

- "Invoice … is already here": that number was entered on this approval before. Compare the date and the amount.
- "This approval is closed": reopen it before you add anything.
- "This day is still to come": a decision or an invoice cannot have a date in the future.
- "The latest decision here is of …": decisions are entered in order. Put a decision you missed in the reference of the next one.

## Related

- [Compare claims with what the council approved](compare-claims-with-approvals.md)
- [Finance: your first day](finance-first-day.md)
