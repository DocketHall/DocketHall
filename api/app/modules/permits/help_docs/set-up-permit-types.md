---
slug: set-up-permit-types
title: Set up permit types, fees and required documents
category: Permits & Licensing
audience: staff
type: howto
sort_order: 410
routes: [preferences-permits]
---

Decide which permits people can apply for, what each form asks, what it costs and who reviews it. You do this before you open online applications and when your fee schedule changes.

## Who can do this

Staff with the **Review Permits & Manage Permit Catalog** permission.

## Before you start

Have your fee schedule, the documents you require and your review order ready. Use the amounts and rules your city has adopted.

## Steps

1. Open [**Permit Preferences**](/app/preferences-permits) and stay on **Permit Catalog & Fees**.
2. To add a category, fill in **New Permit Category**, choose **Form Style** and **Auto-Expiration on Issue**, and select **+ Add Category**.
3. On the category, select **Edit Category & Form**. Choose **Pricing Mode**: **Quote Required**, **Fixed Instant** or **Base + Review**. Enter **Base Fee ($)** and **State Surcharge ($)** if they apply.
4. In the same form, check what you need under **Required Standard Fields**. Turn on **Require approved As-Built drawing before closing** if a drawing is needed, and pick the **Approver Role**. Select **Save Category Settings**.
5. Under **Custom Form Questions**, add your own questions with **+ Add Question**. These save as soon as you add them.
6. Under **Review Workflow Template**, add the review steps in order with **+ Add Step**. These also save at once. Removing a step asks first; permits already submitted keep theirs.
7. Select **Expand** on the category. Add each kind of work with **Add Item**: its name, fee, GL code, and whether it needs **COI**, **Plans** or **Survey**.
8. To ask for other documents, select **Edit** on an item. Under **Other documents**, select **Add Document**, enter its name and a note for applicants, and clear **Required** if not every project needs it. Then save the item. Applicants and staff see which documents have been added. If you rename a document, files added under the old name no longer count toward it.
9. To take money at submission or hold a deposit, select **Edit** on an item and fill in **Charged on submission ($)** or **Refundable escrow ($)**.
10. If you calculate building fees from project value, set up **Building Permit Valuation Fee Brackets** and select **Save Valuation Brackets**.
11. Open **Portal Instructions & Links** for the applicant instructions, fee schedule link and payment instructions. Select **Save Portal Settings**.
12. Open **Email Notifications** to choose who is told about new applications, changes, documents and activity.

## What happens next

- Active categories and items appear to applicants.
- New submissions get the review steps and any upfront fee you set up.
- With **Fixed Instant** and **Auto-issue on payment**, a paid application can be issued with no one touching it. It is held for staff when something else blocks issuance, such as an unfinished review step you set up or a required document that is missing. The payment is recorded, the applicant is emailed about missing documents, and staff issue the permit once they arrive.

## How to undo it

Edit the category or item again. **Remove Category** and **Delete** take entries out of the catalog; if the app refuses, it says why. Removed entries cannot be brought back, so you would add them again. **Reset to Default** replaces the review steps, and **Load Variance Template** replaces the custom questions.

## If something goes wrong

- "A permit type with this name already exists" or "A permit use with this name already exists": choose another name.
- "Only one valuation bracket may have an open-ended upper limit": fill in **Max Valuation ($)** on all brackets but the top one.
- "Payment URL must start with http:// or https://": paste the full address.

## Related

- [Review and issue a permit](review-a-permit.md)
- [Record permit payments, fees and escrow](permit-payments-and-fees.md)
