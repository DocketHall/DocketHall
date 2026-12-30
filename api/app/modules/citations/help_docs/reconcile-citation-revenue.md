---
slug: reconcile-citation-revenue
title: Reconcile citation revenue
category: Utilities & Citations
audience: staff
type: howto
sort_order: 690
routes: [citations-manage/reconciliation]
---

Compare what was billed with what was collected for each accounting code, and export the detail.

## Who can do this

Staff with the **Issue & Manage Municipal Citations** permission. The citations module must be turned on under [**Manage Modules**](/app/modules).

## Before you start

Record the payments you have received. Citations should have a **GL Account Code**.

## Steps

1. Open [**GL Reconciliation**](/app/citations-manage/reconciliation).
2. Choose a status, and **From date** and **To date** if you want a period.
3. Read **Total Billed**, **Collected** and **Outstanding** for each **GL Account Code**.
4. Select **Export Reconciliation CSV** to download the matching records.

## What happens next

This page counts citations only. For all city billing, staff who manage licenses can use **GL & Reconciliation** under [**License & Other Fees**](/app/license-fees). It counts only the kinds of bill and fee that they have permission to manage.

Nothing is changed. The date range, and the "Paid At" column of the file, use the date a bill was paid. For a partly paid bill that is its latest payment. A bill with no payment counts on the date it was created. It is not a report of each payment by the day it arrived, so check it against your bank deposits.

**Total Billed** is all that was charged. **Outstanding** is what the city still asks for. A fee that was waived or refunded, belongs to a denied permit, or was moved to property taxes stays in the first and is not in the second, so **Collected** and **Outstanding** may add up to less than **Total Billed**. Paying one bill too much does not lower what another owes. The file has the same three amounts for each record, and they add up to the totals on the screen.

## How to undo it

Nothing to do.

## If something goes wrong

- "No billing records match the selected filters.": widen the dates or choose **All Statuses**.
- Amounts appear as "(Unassigned)": those citations have no accounting code.

## Related

- [Issue a citation and use the ledger](issue-a-citation.md)
