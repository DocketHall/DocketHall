---
slug: utility-late-fees-and-tax-roll
title: Apply utility late fees and prepare the tax roll
category: Utilities & Citations
audience: staff
type: howto
sort_order: 640
routes: [utilities-manage/delinquency]
---

Add late fees to overdue utility bills, and at year end certify past-due balances to property taxes.

## Who can do this

Staff with the **Manage Utility Accounts & Billing Statements** permission. The utility billing module must be turned on under [**Manage Modules**](/app/modules). Late fees also need the **Utility Late Fees** feature. Without it the screen shows only the tax roll.

## Before you start

- [Check the late fee and tax roll rules](set-utility-rates.md).
- Record all payments you have received.
- Email the statements that still wait for it. Until then they get no late fee.
- Know your city's and county's dates and requirements. DocketHall does not check them.

## Steps

Open [**Late Fees & Tax Roll**](/app/utilities-manage/delinquency).

To add late fees:

1. Read **City Rule** under **Late-Fee Aging**.
2. Select **Apply Late Fees to Overdue Utility Bills**.
3. Check the total, the number of bills, the number of statements left out and the number of emails, then select **Apply late fees**.

To certify to property taxes:

1. Under **Year-End Delinquent Utility Roll (Certify to Property Taxes)**, set **Tax Year**.
2. Check every account listed. Use **Export CSV** or **Generate Tax Roll PDF** to review it. A roll of more than 3,000 accounts has one PDF button for each 3,000, and each PDF is signed by itself.
3. Look under **Left Out: No Parcel ID**. The county needs a parcel ID, so these accounts are not certified or exported. To include one, enter its **Parcel ID** and select **Save**.
4. Select the **Certify** button, which shows the number of accounts.
5. Read the message and select **Certify accounts**.

## What happens next

- To have late fees added every day without this button, [charge them automatically](charge-late-fees-automatically.md).
- A bill gets at most one late fee. Bills past the due date and grace period qualify. Customers with an email address on the bill are emailed. While outgoing email is not set up, the question before the fees says that no customer will be emailed.
- A statement that waits to be emailed is left out until you email it or mail it on paper. After that, the fee counts from its due date plus the grace period, as for any other bill. A customer without an email address is charged as usual, because DocketHall does not know when you sent the paper. While outgoing email is not set up, nothing is left out, and every customer is charged that way.
- Only money that is past due is listed and certified. Charges on a bill whose due date has not passed, or that has none, stay on the account.
- Certifying takes the certified amount off each balance and marks past-due bills **Certified to property tax**. A bill not yet due stays payable for its own charges, with a line showing what was certified. Customers are not emailed.
- Accounts without a parcel ID keep their balances and their open bills. The message at the end lists them.
- Download **Certified roll CSV** or **Certified roll PDF** and send it to the county. DocketHall does not send it.

## How to undo it

Certification cannot be undone. A late fee cannot be removed with a single button. The bill can be waived from [**Statements & Ledger**](/app/utilities-manage/ledger), but that waives all charges of that bill, not just the fee. What it carried from earlier bills is still owed.

## If something goes wrong

- "No overdue utility bills need a late fee": nothing is past due, or the fee was already added. If statements were left out because nobody emailed them yet, the message says how many.
- The roll is empty: no account has a past-due amount over **Tax Cert Minimum Balance ($)**, or they are already certified for that year.
- An account is missing or wrong: check that it has a parcel ID, fix payments, then reload the page.

## Related

- [Set utility rates and city rules](set-utility-rates.md)
- [Find utility statements and record payments](utility-statements-and-payments.md)
