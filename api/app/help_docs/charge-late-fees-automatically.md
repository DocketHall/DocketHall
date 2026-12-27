---
slug: charge-late-fees-automatically
title: Charge late fees automatically
category: Administration
audience: staff
type: howto
sort_order: 216
routes: [automatic-late-fees]
---

Add late fees to overdue bills once a day, and remind people who have not paid. This is off until you turn it on.

## Who can do this

Staff with the "Manage All Bills, Payments, Late Fees & Utility Accounts" permission.

## Before you start

- Check what your ordinances allow. DocketHall does not check the amount.
- Record the payments you have received, so that nobody who paid is charged.
- For utility bills, [check the late fee rule](set-utility-rates.md). They follow that rule, not the fee on this page.

## Steps

1. Open [**Automatic Late Fees**](/app/automatic-late-fees).
2. Check **Charge late fees automatically every day**.
3. Choose the **Kind of Fee** and enter the late fee. Enter 0 to charge no fee and only send reminders.
4. Set **Grace Period (Days)**.
5. To email payers, keep **Email payers when a late fee is added, and remind them while a bill is unpaid** checked, and set **First Reminder (Days)**.
6. Select **Save Late Fees**.
7. If bills are already overdue, a message shows how many the next daily run will charge, and the total. Select **Save and charge late fees** to go ahead, or **Cancel** to save nothing.

## What happens next

- The daily run adds the fee to each bill that is past its due date and grace period. A bill gets at most one late fee.
- Contested, dismissed and waived bills are skipped. So are bills without a due date, and bills of a module that is turned off.
- A utility statement that waits to be emailed gets no fee and no reminder until you email it or mail it on paper. The question counts these. A customer without an email address is charged as usual, and so is everyone while outgoing email is not set up.
- Payers with an email address on the bill are told about the fee. Reminders repeat every 30 days until the bill is paid.
- While [outgoing email is not set up](set-up-outgoing-email.md), the page says so. Fees are still charged, but nobody is told. No reminder is recorded, so reminders start once email works.
- You can still add late fees by hand.

## How to undo it

Uncheck **Charge late fees automatically every day** and save. Fees already added stay. A late fee cannot be removed on its own.

## If something goes wrong

- Nobody was charged: check that the setting is on, and that the bills have a due date and are past the grace period.
- Utility bills get no fee: check the **Utility Late Fees** feature under [**Manage Modules**](/app/modules), and the late fee rule.
- The page is missing from the menu: ask an administrator for the permission.

## Related

- [Apply utility late fees and prepare the tax roll](utility-late-fees-and-tax-roll.md)
- [Import citations and add late fees](import-citations-and-late-fees.md)
- [Bill and collect license and other fees](license-and-other-fees.md)
