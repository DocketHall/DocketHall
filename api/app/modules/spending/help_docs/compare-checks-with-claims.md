---
slug: compare-checks-with-claims
title: Compare the checks that were written with the claims
category: Utilities & Citations
audience: staff
type: howto
sort_order: 682
routes: [checks]
---

See whether every check of a month has a claim of the same amount, and whether a check number is missing.

This is not accounting software, and it does not replace the reconciliation of your bank account. It only compares two reports of CTAS.

## Who can do this

- Staff with the **Manage Spending Approvals & Their Invoices** permission can import a register.
- Staff with only **View Spending Approvals** can read what was found.

Residents never see this page. It is off until an administrator turns on **Spending Approvals** under [**Manage Modules**](/app/modules).

## Before you start

- [Import the claims](compare-claims-with-approvals.md) of the same month first.
- In CTAS, save the Disbursements Register of the month as a PDF. A meeting packet that has it works too, but not a scan.

## Steps

1. Open [**Checks Compared**](/app/checks).
2. Under **Disbursements Register (PDF)**, choose the file.
3. Select **Import Register**.
4. Choose the **Month**, and read the four lists:
   - **Another Amount**: the claims that name a check add up to something else than the check. Often the check was voided and its claim still stands.
   - **Claims Without a Check**: the check of the claim is in no register that you imported.
   - **Missing Check Numbers**: numbers that were passed over. Ask what became of them.
   - **Paid Without a Claim**: payroll is usually here. Anything else should have a claim.

One check can pay several claims. They are added up before they are compared.

## What happens next

The import is kept in the audit log. Nobody is emailed, and nothing is sent to CTAS.

## How to undo it

Payments cannot be deleted here. Correct them in CTAS and import the register again: those that are here already are brought up to date and not added twice.

## If something goes wrong

- "This is not a Disbursements Register report of CTAS": choose the report with that title.
- "The payments add up to …, but the report prints …": nothing was imported. Save the report again in CTAS.
- A number is called missing although the check is fine: import the register of the month before, which may have it.

## Related

- [Compare claims with what the council approved](compare-claims-with-approvals.md)
- [Track what the council approved to spend](track-spending-approvals.md)
