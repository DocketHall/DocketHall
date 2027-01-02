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
3. On the category, select **Edit Category & Form**. Choose **Pricing Mode**: **Quote Required**, **Fixed Instant**, **Base + Review** or **By Project Value**. Enter **Base Fee ($)** and **State Surcharge ($)** if they apply. **By Project Value** takes no base fee.
4. In the same form, check what you need under **Required Standard Fields**. Turn on **Require approved As-Built drawing before closing** if a drawing is needed, and pick the **Approver Role**. If only some projects need the drawing, write what makes them need it under **Only When the Project Meets One of These**, one on each line, such as "New foundation". Staff then decide it on each permit. Left blank, every permit of the category needs the drawing. Select **Save Category Settings**.
   - If the city must decide on this kind of permit within a number of days, fill in **Days to Decide**, such as 60. If the city can extend that, fill in **Total Days if Extended**, such as 120: both count from the day the application is complete. Leave them blank for a kind of permit with no deadline. Ask your city attorney which kinds have one.
   - Under **Contractor Registration**, choose whether the contractor must be registered with the city: **Not needed**, **Warn staff**, or **Required before issue**. Staff can still issue a held permit if they give a reason. It does not apply when the owner does the work, or while contractor registration is turned off.
5. Under **Custom Form Questions**, add your own questions with **+ Add Question**. These save as soon as you add them, and every application in the category is asked them.
   - To ask something of one item only, such as the height of a fence, select **Edit** on the item in step 7 and add the question under **Questions for This Item**. Applicants answer it after the questions of the category.
   - For the applicant's mailing address, choose **Applicant’s Address** as the **Answer Type**. It starts with the one saved on their account, and they can change it. **Applicant’s Email** and **Applicant’s Phone** work the same way. **Applicant’s Name** is left blank, so that it can serve as a signature.
   - Removing a question does not remove the answers already given to it.
6. Under **Review Workflow Template**, add the review steps in order with **+ Add Step**. These also save at once. Removing a step asks first; permits already submitted keep theirs.
7. Select **Expand** on the category. Add each kind of work with **Add Item**: its name, fee, GL code, and whether it needs **COI**, **Plans** or **Survey**. On a construction permit, the certificate of insurance (**COI**) is asked for only when a contractor does the work, not when the owner does. When you edit an item, tick **Gives occupancy certificate** for work that makes a building ready to live in; other items give a certificate of completion.
   **Fee** takes one amount, such as $75 or $50/year, which is what applicants pay. Write anything else about the price, such as "Varies by size", in **Fee note**. Applicants read both; a note alone means that staff work out the fee.
8. To ask for other documents, select **Edit** on an item. Under **Other documents**, select **Add Document**, enter its name and a note for applicants, and clear **Required** if not every project needs it. Then save the item. Applicants and staff see which documents have been added. If you rename a document, files added under the old name no longer count toward it.
9. To take money at submission or hold a deposit, select **Edit** on an item and fill in **Charged on submission ($)** or **Refundable escrow ($)**. Only the amount in **Refundable escrow ($)** is asked for and collected. An escrow written only in the fee note is not, and the item list warns you.
   - To charge by a formula instead, fill in **Fee formula (used instead of that amount)**, such as $50 + $8 per $1,000 of value. "value" is the project value, which the applicant must then give. You can use brackets, "min", "max" and "round_up": max($75, 1.5% of value) charges at least $75, and $50 + $8 × round_up(value / 1000) charges for each $1,000 begun.
10. If you calculate building fees from project value, set up **Building Permit Valuation Fee Brackets**, from the lowest **Max Valuation ($)** to the highest, and select **Save Valuation Brackets**. Then set **Pricing Mode** to **By Project Value** on each category charged that way. Text such as "Valuation-based" in an item's fee note does not do this by itself.
11. Open **Portal Instructions & Links** for the applicant instructions, fee schedule link and payment instructions. Under **Other Agencies That Approve Permits**, list the agencies whose approval your permits may need, one on each line: staff then choose from them on a permit. Select **Save Portal Settings**. While Stripe card payment is on and there is an external payment page, emails leave the payment instructions out, because they are about that page.
12. Open **Email Notifications** to choose who is told about new applications, changes, documents and activity.

## What happens next

- Active categories and items appear to applicants.
- With **Days to Decide**, each application shows its deadline and staff are warned before it. A change here also moves the deadline of applications that still wait for a decision, and you are asked first. A permit with its own number of days keeps it.
- New submissions get the review steps and any upfront fee you set up.
- With **By Project Value**, the applicant must give a project value. They are billed the bracket fee for it, a state surcharge if the category has one and, when the item needs **Plans**, a 65% plan review fee. An item with its own formula, plain amount or **Charged on submission ($)** is billed that instead. A formula adds no plan review fee. Correcting the value before approval works the fee out again, unless staff have adjusted or waived it. When the applicant corrects the value, a fee that staff worked out is kept too: see [Record permit payments, fees and escrow](permit-payments-and-fees.md).
- The state surcharge of a **By Project Value** permit, or of an item whose formula uses the value, is the value times **Default Surcharge Rate**, and at least the category's **State Surcharge ($)**. The rate is under **Configure** in the inspector's report; see [Permit reports and revenue](permit-reports.md). Set it to 0 if your state charges a flat amount. If your state charges a lower rate on part of a large project, correct the amount under **Fees & Escrow**.
- With **Fixed Instant** and **Auto-issue on payment**, a paid application can be issued with no one touching it. It is held for staff when something else blocks issuance, such as an unfinished review step you set up or a required document that is missing. The payment is recorded, the applicant is emailed about missing documents, and staff issue the permit once they arrive.

## How to undo it

Edit the category or item again. **Remove Category** and **Delete** take entries out of the catalog, a category with all its items. You are asked first. Permits already applied for stay, but cannot be renewed. Removed entries cannot be brought back, so you would add them again. **Reset to Default** replaces the review steps, and **Load Variance Template** replaces the custom questions.

## If something goes wrong

- "A permit type with this name already exists" or "A permit use with this name already exists": choose another name.
- "Enter the days to decide first": an extended number needs **Days to Decide** too, and must be larger.
- "Only one valuation bracket may have an open-ended upper limit": fill in **Max Valuation ($)** on all brackets but the top one.
- "Enter a web address that starts with https:// or http://": paste the full address.
- "Bracket 2 must have a higher Max Valuation than bracket 1": put the brackets in order. Nothing was saved.

## Related

- [Review and issue a permit](review-a-permit.md)
- [Record permit payments, fees and escrow](permit-payments-and-fees.md)
