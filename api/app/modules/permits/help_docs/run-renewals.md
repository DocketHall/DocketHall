---
slug: run-renewals
title: Bill and remind for renewals
category: Permits & Licensing
audience: staff
type: howto
sort_order: 485
routes: [renewals]
---

Create renewal bills for annual licenses, compliance inspections and contractor registrations that are coming due.

## Who can do this

You need two permissions: **Manage Contractors, Compliance Programs & Renewals** to see the menu, and **Review Permits & Manage Permit Catalog** to load and save the records.

## Before you start

Records need expiration or next inspection dates. Email must be set up if notices should go out.

The server also does this by itself once a day, looking 60 days ahead, with email on and default fees of $100 for licenses and contractors and $75 for inspections. An annual license is billed what the permit catalog charges for it today, not what the old permit cost. The default is used only when the catalog names no amount. Keep your records right even if you never use the button.

## Steps

1. Open [**Recurring Renewals**](/app/renewals).
2. Choose the **Lookahead Window**. Items that expired in the last 90 days are included.
3. Set **Default License Fee ($)**, **Default Inspection Fee ($)** and **Default Contractor Fee ($)**.
4. Leave **Send Email Notices** checked to email each payer who has an address.
5. Read the list, then select **Generate Renewal Bills & Notices**. You are told how many bills there are, what they add up to and how many people are emailed. Nothing is made until you confirm.

## What happens next

- A bill is created once per item per year. Items that already have one are skipped.
- A renewal is charged once. If the holder has already sent in a renewal, no bill is made. If the bill came first, the renewal shows a fee of $0.00 and names the bill, with what is unpaid of it. An unpaid bill does not keep you from issuing the renewal. When the bill is paid, a license whose type is issued on payment is issued by itself.
- Bills appear under [**License & Other Fees**](/app/license-fees).
- A revoked renewal is final. The license it renewed gets no reminder and no new bill, its open renewal bill is waived, and money already paid stays recorded. The holder cannot renew it online. To let them renew, select **Renew** yourself in the [**Permit Review Queue**](/app/permits-review). A renewal that was denied, withdrawn or cancelled leaves the license due as before.
- Paying a bill does not change the expiration date of the old record. Update the license, program or permit yourself. For an annual license permit, select **Renew** in the [**Permit Review Queue**](/app/permits-review).

## How to undo it

Waive or delete an unwanted bill under [**License & Other Fees**](/app/license-fees). Notices already sent cannot be recalled. Because the daily run can create a deleted bill again while the item is still due, waiving is safer than deleting.

## If something goes wrong

- The button is unavailable: everything listed already has a bill.
- Someone got no notice: add their email to the record. The bill is still created.
- The page says that outgoing email is not set up: bills are still created, and no notice is emailed. [Set up outgoing email](set-up-outgoing-email.md). Notices are not sent later for bills that already exist.

## Related

- [Bill and collect license and other fees](license-and-other-fees.md)
- [Keep contractor licenses up to date](manage-contractors.md)
