---
slug: bill-utility-customers
title: Bill utility customers from meter readings
category: Utilities & Citations
audience: staff
type: howto
sort_order: 630
routes: [utilities-manage/batch]
---

Upload a file of meter readings to create a batch of utility statements, then download or mail them.

## Who can do this

Staff with the **Manage Utility Accounts & Billing Statements** permission. The utility billing module must be turned on under [**Manage Modules**](/app/modules). The **Batch CSV Statement Import** feature must be on.

## Before you start

- [Check the rates](set-utility-rates.md). Charges are calculated from what is saved now.
- Prepare a CSV file with one row per account, at most 5,000 rows and 5 MB.
- To mail statements, an administrator must set up **Print & Mail** under [**Email & Integrations**](/app/integrations).

## Steps

1. Open [**Meter Reader & Billing**](/app/utilities-manage/batch).
2. Select **Download CSV Template** and fill it in. Delete the sample rows.
3. Each row needs `account_number` and `customer_name`. Usage is `cur_read` minus `prev_read`, unless you fill in `total_consumption`. A current reading lower than the previous one is not billed. Check it, or for a replaced or rolled-over meter enter the usage in `total_consumption`. Dates can be written 2026-12-31 or 12/31/2026. For the mailing address, put an apartment or unit in `mailing_address_line2`, and fill in `mailing_city`, `mailing_state` and `mailing_zip` together. A file without those three columns still works if the second line reads like "Oakdale, MN 55000".
4. Decide about `previous_balance`. Leave it blank to carry over what the account still owes. If you leave it blank, leave `payments` blank too, or recorded payments are taken off twice. If you type a balance, it replaces what DocketHall has. A balance lower than what the account owes, including 0.00, is refused.
5. Leave `outside_city` blank to keep what each account says. Enter `yes` or `no` only to change it. A new account is inside the city unless you enter `yes`.
6. Choose the file and select **Upload CSV & Generate Bills PDF**. Read how many statements it makes, their total and how many earlier ones they replace, then select **Create statements**.
7. Read the result and fix any rows that were not billed. Upload only the fixed rows. A row for service dates that the account was already billed for is left out, so uploading a file twice does not bill anyone twice.
8. Select **Download Combined Statements PDF** and check several statements. One file holds at most 200 statements. A larger batch has a button for each 200, and you need them all.
9. When the statements are right, select **Email Residents**. For more than one customer, read the count and select **Email customers**. Nobody is emailed before that.
10. To mail them, select **Send via Mail Service**, read the count and select **Mail statements**.

## What happens next

- Each row creates an unpaid bill, at the regular rates or, for an account outside the city, at the outside rates. A statement at the outside rates says "Rates Applied: Outside the city". An account that does not exist yet is created, and the result lists its number. Check those numbers, because a mistyped one makes a second account. Existing account details are updated from the file.
- A credit on the account is used first. If it is more than the charges, the bill is for $0.00 and shows the credit that is left.
- Earlier unpaid bills for the account are marked **Rolled over to next statement**, so the amount is owed once, on the new bill.
- The upload does not email anyone. **Recent Statement Batches** shows how many emails are not sent yet. **Email Residents** sends one email to each customer who has an address on file and still owes something, and does not send it twice. To email a single customer, select **Email Resident** beside the bill. A statement gets no late fee and no reminder while it waits for its email, unless it was mailed on paper. If its due date has passed when you send it, you are asked first and told how many are past due.
- While the city takes payments online and residents can look up utility bills, each statement gives the address to pay it.
- A statement with nothing to pay is marked **Paid**.
- Mailing skips accounts marked paperless, accounts without a complete mailing address, statements with nothing left to pay and statements already mailed.
- The mail service reports where each letter is. A letter it cancels shows **Canceled**. It was not sent, and DocketHall does not send it again, so print that statement and mail it yourself.

To record a payment from this screen, select **Record Payment** beside the bill, fill in **Method** and **Check / Reference #**, then select **Confirm Payment**. The message says whether the customer was emailed a receipt.

## How to undo it

A batch cannot be undone as a whole. An unpaid bill with no payments can be deleted one at a time from [**Statements & Ledger**](/app/utilities-manage/ledger). Deleting a bill opens the earlier bills that rolled over into it again, with what is owed on them. Check your file before uploading. Mailed and emailed statements cannot be recalled.

## If something goes wrong

- "Not billed again: bill … already covers this usage": the account has a bill for some of the same service dates and the same meter. If that bill is wrong, delete or waive it, then upload the row again. A new period may start on the day the last one ended. Rows without service dates are compared by billing date, due date and readings.
- "Missing account_number or customer_name": fill in both on that row.
- "Fill in mailing_city, mailing_state and mailing_zip together": the row has only some of them. Without all three no letter can be sent.
- "Invalid mailing_zip": a ZIP that starts with 0 loses it in some spreadsheets. Format that column as text.
- "Invalid cur_date or service_period_to": write the date as 2026-12-31 or 12/31/2026.
- "The current reading is lower than the previous reading": check both readings, or enter `total_consumption`.
- "This account owes …, but the previous balance given is …": leave `previous_balance` blank. To lower the debt, record the payment or use `adjustments`. If the file replaces a statement you made by mistake, delete that bill first.
- "This account has a credit of …, but the previous balance given is …": leave `previous_balance` blank to use the credit. When the file says `0.00`, the credit is used, and the result says so.
- "Nothing was billed. The water rate is $0": the file has usage that would not be charged. Nothing in the file was saved. [Enter the rate, or mark the $0 charge as correct](set-utility-rates.md), then upload the same file again. The same goes for the sewer rate.
- "Outgoing email is not set up": ask an administrator to set it up, then select **Email Residents** again.
- "Calculated total due cannot be negative": check the payments, adjustments and balance.
- "No rates are entered for accounts outside the city": [enter them](set-utility-rates.md), then upload those rows again.
- "Print & Mail integration is not enabled": ask an administrator to set it up.
- Each statement says how to get another format, from the accessibility contact in [**PDF Accessibility**](/app/pdf-accessibility) or, without one, City Hall's phone number.

## Related

- [Find utility statements and record payments](utility-statements-and-payments.md)
- [Manage utility accounts and transfers](manage-utility-accounts.md)
