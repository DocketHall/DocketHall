---
slug: import-citations-and-late-fees
title: Import citations and add late fees
category: Utilities & Citations
audience: staff
type: howto
sort_order: 680
routes: [citations-manage/tools]
---

Add or update many citations from a CSV file, and add a late fee to overdue ones.

## Who can do this

Staff with the **Issue & Manage Municipal Citations** permission. The citations module must be turned on under [**Manage Modules**](/app/modules).

## Before you start

- Prepare a CSV file of at most 5,000 rows and 5 MB.
- Set due dates on citations you expect to charge late fees on.

## Steps

Open [**CSV Import & Late Fees**](/app/citations-manage/tools).

To import:

1. Select **Download Template CSV**.
2. Delete the sample rows. The template includes a utility row.
3. Put `citation` in `bill_type` on every row. A row with a blank or misspelled type is not imported.
4. Choose your file. Check **Email notices** only if people should be emailed now.
5. Select **Import CSV**.
6. If the file changes citations you already have, you are asked first. Read each change, old value first, then select **Import these changes**, or **Cancel** to import nothing. The question also names each row that has neither a payer nor an address. You are also asked before more than one person is emailed.
7. Read any rows that were not imported.

To add late fees:

1. Enter **Overdue Late Fee ($)**.
2. Check **Email past-due notices** if wanted.
3. Select **Apply Late Fees to Overdue Bills**.
4. Check the total and count, then select **Apply late fees**.

## What happens next

- A row with a new or blank `reference_number` creates a citation. A row matching an existing number updates it, so include all its details: a blank cell clears what was there. The audit log keeps the old and new values. The amount can change while the citation is open, but not to less than was already paid. A late fee added here is not in your file: it stays, on top of the file's amount, and the question names both.
- Only an open bill is changed. One that is paid, waived, refunded, rolled over or certified to property tax is left as it is. The question and the result name each row that is left out, and why. To change a waived or refunded bill, reopen it first.
- A due date in the past is accepted, for older citations. If one of those is emailed, the email says that it is past due.
- With **Email notices** checked, at most 200 emails are sent per file.
- While outgoing email is not set up, the screen says so, and the counts of emails are zero.
- A late fee is added once to each unpaid or partly paid citation past its due date. Contested, dismissed and waived citations are skipped. There is no grace period here.

## How to undo it

There is no single undo. Delete wrongly imported unpaid citations one at a time in the [**Citations Ledger**](/app/citations-manage). A late fee cannot be removed on its own. Sent emails cannot be recalled.

## If something goes wrong

- "Insufficient permissions for utility billing": a row has a blank or `utility` bill type. Nothing was imported. Fix the file and try again.
- "Invalid due_date": use 2026-12-31 or 12/31/2026.
- "No overdue bills ... need a late fee": nothing qualifies.

## Related

- [Issue a citation and use the ledger](issue-a-citation.md)
