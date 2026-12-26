---
slug: rental-and-fire-compliance
title: Rental and fire compliance inspections
category: Permits & Licensing
audience: staff
type: howto
sort_order: 480
routes: [compliance-programs]
---

Track properties that are inspected on a repeating cycle, such as rentals and commercial fire safety, and record each result.

## Who can do this

You need two permissions: **Manage Contractors, Compliance Programs & Renewals** to see the menu, and **Review Permits & Manage Permit Catalog** to load and save the records. **Rental & Fire Compliance Programs** must be turned on.

## Before you start

Know the address, the owner or local agent, and how often your city inspects this kind of property.

## Steps

1. Open [**Rental & Fire Compliance**](/app/compliance-programs).
2. Select **+ Register Property**, choose **Program Type**, fill in the address and contacts, set **Cycle (Months)** and **Next Inspection Due**, and select **Add Program**.
3. After a visit, select **Record Inspection**, choose **Result**, enter the date and inspector, and select **Save Result**. A **Failed** result needs notes that say what must be corrected.
4. Open the **Cert** PDF link to print the certificate for a property that has passed. It ends with how to get another format, from the accessibility contact or, without one, City Hall's phone number. If it has not passed, only an administrator can issue one: they select **Issue Certificate Anyway** in the row's ⋯ menu and give a reason.
5. To remind local agents, select **Send 30-Day Reminders**. You are told how many emails will go out, and nothing is sent until you confirm.

## What happens next

- **Passed**: the next date moves ahead by the cycle and a certificate number is given if there was none. New numbers start with COC. A number given earlier stays as it is.
- **Failed**: the program is marked **Non-Compliant** and is due again in 30 days. The local agent is emailed your notes and the new due date. Without an **Agent Email** nobody is emailed, and the page says so.
- **Conditional**: it is due again in 30 days and its status does not change.
- A visit whose day has passed is marked and counted as **Overdue**, also for a **Non-Compliant** property waiting for its reinspection.
- A certificate printed for a property that is overdue, or whose program is suspended or inactive, says so. The page its QR code opens shows the status, the last result and whether the next inspection is overdue.
- Reminders go to the local agent's email for active and **Non-Compliant** programs that are overdue or due within 30 days. After a failed inspection, the email asks for a reinspection.
- A certificate issued without a pass says so. The reason and the administrator's name go in the audit log. The next recorded result ends it.
- Active programs that are coming due also appear under [**Recurring Renewals**](/app/renewals).

## How to undo it

Select **Edit** to correct dates, status or certificate number, then **Save Program**. **Delete**, in the row's ⋯ menu, removes the program for good. Sent reminders cannot be recalled.

## If something goes wrong

- There is no **Cert** link: the property's latest inspection has not passed.
- No reminder reached someone: check **Agent Email**. Owners without one are skipped.
- "Compliance program reminders were recently sent.": wait a few minutes.
- A date is refused: an inspection that was made cannot be dated in the future, and the next one cannot be due before it.
- "An inspection on … is already recorded": the property keeps the result of its latest visit, so an older one cannot be recorded over it. If the date on file is wrong, edit the program first and correct the last inspection date.
- A message counts reminders as not sent, or the page says that outgoing email is not set up: [set up outgoing email](set-up-outgoing-email.md). Contact those agents yourself until then.

## Related

- [Run renewals](run-renewals.md)
- [Look up a property](look-up-a-property.md)
