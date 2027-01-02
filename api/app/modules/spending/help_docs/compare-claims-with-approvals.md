---
slug: compare-claims-with-approvals
title: Compare claims with what the council approved
category: Utilities & Citations
audience: staff
type: howto
sort_order: 681
routes: [claims]
---

Bring in the claims that CTAS lists, see which ones belong to an approval, and find a bill that may have been entered twice.

This is not accounting software. It pays nobody, and it sends nothing to CTAS. The claims here are a copy to compare with.

## Who can do this

- Staff with the **Manage Spending Approvals & Their Invoices** permission can import claims and count them toward an approval.
- Staff with only **View Spending Approvals** can read and search them.

Residents never see this page. It is off until an administrator turns on **Spending Approvals** under [**Manage Modules**](/app/modules).

## Before you start

In CTAS, save the Claims History report of the month as a PDF. A meeting packet that has the report in it works too. A scan does not: the report must be the PDF that CTAS made.

## Steps

### Import the claims

1. Open [**Claims**](/app/claims).
2. Under **Claims History Report (PDF)**, choose the file.
3. Select **Import Claims**.

The page says how many claims were added and what they add up to. Everything is imported, or nothing: when the claims do not add up to the total that the report prints, the page says so and keeps none of them.

You can import a report again, for example after the council has approved the claims. Claims that are here already are brought up to date and not added twice.

### Count a claim toward an approval

1. In the row of the claim, choose the approval. Those of the same vendor come first, and then those with the same account code.
2. Select **Count**.

The claim is then an invoice of that approval. You are asked first, and must write a reason, when it goes past the limit or the approval's last day has passed.

Most claims, such as the electric bill, have no approval of their own. Leave them as they are.

### Find what to look at

- **Without an Approval** leaves the claims that count toward no approval.
- **Look at These** leaves the claims that the report does not mark as approved, and those marked **Entered twice?**. Such a claim has the same vendor and the same amount as another one within 25 days. It may still be right: compare the two bills.

## What happens next

- What is left of the approval changes at once on [**Spending Approvals**](/app/spending).
- The import is kept in the audit log. Nobody is emailed.

The staff assistant can answer questions about claims, approvals and checks, such as what one vendor billed this year. It uses only the reports that you imported, and it changes nothing. Check an answer against the list.

## How to undo it

To take a claim back from an approval, open the approval and select **Delete** beside the invoice with the number of the claim. The claim stays in the list. Claims cannot be deleted here. Correct them in CTAS and import the report again.

## If something goes wrong

- "This is not a Claims History report of CTAS": choose the report with that title, not the disbursements register.
- "The last page of the report, with its total, is missing": save the whole report and try again.
- "These claims are in the file more than once": the packet has the report twice. Import the report by itself.
- Some claims "have another amount than the invoice": the amount changed in CTAS after you counted the claim. Delete that invoice and count the claim again.

## Related

- [Compare the checks that were written with the claims](compare-checks-with-claims.md)
- [Track what the council approved to spend](track-spending-approvals.md)
