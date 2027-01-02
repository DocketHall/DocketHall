---
slug: manage-contractors
title: Keep contractor licenses up to date
category: Permits & Licensing
audience: staff
type: howto
sort_order: 470
routes: [contractors]
---

Register contractors, track their license, insurance and bond dates, and approve registrations sent in online.

## Who can do this

You need two permissions: **Manage Contractors, Compliance Programs & Renewals** to see the menu, and **Review Permits & Manage Permit Catalog** to load and save the records. **Contractor Licensing & Registry** must be turned on.

## Before you start

Have the license number, business name, expiration dates and certificate of insurance.

To add many contractors at once, an administrator can send a spreadsheet (CSV file) to the contractor import. It has no screen. Its template has an `insurance_expires_at` column for the insurance expiry date, written as YYYY-MM-DD. It may be left blank.

A row whose license number is already on file updates that contractor. A blank cell, or a column the file does not have, keeps what is already stored; `license_number` and `business_name` are always required. In the `status` column write `active`, `pending`, `suspended`, `expired` or `revoked`. A row with any other word is reported and left out, and nothing about that contractor changes. So is a row that would make a contractor with an expired license active: write `expired` for that one. A new contractor with no status is added as active, and one with no license type as a General Contractor.

## Steps

1. Open [**Contractors & Licenses**](/app/contractors).
2. To add one, select **+ Register Contractor**, fill in the form and select **Add Contractor License**. **Bond Amount** is one amount, such as $50,000, or empty.
3. To change one, select **Edit**, then **Save License**.
4. To approve an online registration, search for it with the status filter set to **Pending**, check the documents and that the person who registered works for that contractor, then select **Approve** on its row. The contractor is emailed. A registration whose license has expired cannot be approved: select **Edit** and enter the renewed license's date first.
5. To add a certificate or other file, pick its type and select **+ Upload / Replace Doc**. An older file of the same type is marked **Superseded**. **Supersede** marks an old one; **Restore** brings it back.
6. To remind contractors, select **Send 30-Day Renewal Reminders**. You are told how many emails will go out, and nothing is sent until you confirm.

## What happens next

- **Compliance Gate** shows **Compliant** or **Blocked** with the reason.
- A contractor needs an insurance date that has not passed, or with no date, a certificate on file. Without either one, the contractor is **Blocked**.
- A permit shows its contractor as **Registered**, **Pending review** or **Not registered**, or says that the owner does the work. Each kind of permit can [ask for a registered contractor](set-up-permit-types.md).
- When you approve a registration, open permits that gave its license number are linked to it.
- A permit for a blocked contractor cannot be issued unless staff override the check.
- On a permit, a contractor who is not blocked shows as **Licensed & Insured**.
- A contractor’s certificate counts as the **Certificate of Insurance** that a permit asks for, unless the insurance date has passed.
- A contractor you approve is emailed. When something still holds back permits, such as missing insurance, the email says what is needed instead of saying the registration is approved.
- Reminders are emailed to contractors with an email address who are blocked, including those with no insurance on record, or have a date within 30 days. Registrations with the status **Pending** get none until you review them, and those with the status **Revoked** get none.
- A contractor who changes their license details online may go back to **Pending** for you to check. Anyone can type a license number when they register, so a permit that names the number does not use the registration until you have reviewed it once.

## How to undo it

Edit the record again, or set **Status** to **Suspended**. To take a registration away, set **Status** to **Revoked**. You are asked before either; setting it back to **Active** restores it. A contractor who is suspended or revoked is **Blocked** and cannot change the registration online.

Revoking also waives the contractor's open registration renewal bills, and no new ones are made. Money already paid stays recorded: a partly paid bill is waived for the rest only, and a refund is up to you, under [**License & Other Fees**](/app/license-fees). Setting the status to anything else opens the bills that revoking waived, so the contractor owes them again. Suspending leaves bills as they are. **Delete** (in the row's ⋯ menu) and the × beside a file cannot be undone. Sent reminders cannot be recalled.

## If something goes wrong

- "Another contractor has this license number": search for it and edit that record.
- "This license expired on …, so the registration cannot be approved": enter the expiration date of the renewed license, then approve.
- "These reminders were recently sent.": wait a few minutes.
- A message counts reminders as not sent, or the page says that outgoing email is not set up: [set up outgoing email](set-up-outgoing-email.md). Contact those contractors yourself until then.
- The page says you do not have permission: ask an administrator for both permissions above.

## Related

- [Run renewals](run-renewals.md)
- [Review and issue a permit](review-a-permit.md)
