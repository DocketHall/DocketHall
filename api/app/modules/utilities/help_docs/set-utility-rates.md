---
slug: set-utility-rates
title: Set utility rates and city rules
category: Utilities & Citations
audience: staff
type: howto
sort_order: 610
routes: [utilities-manage/rates]
---

Set the water and sewer rates, extra charges, late fee rules and the wording printed on utility statements. Do this before your first billing run and whenever the city changes its rates.

## Who can do this

Staff with the **Manage Utility Accounts & Billing Statements** permission. The utility billing module must be turned on under [**Manage Modules**](/app/modules).

## Before you start

Have the city's adopted rates, late fee rules and remittance address at hand.

## Steps

1. Open [**Rates & City Rules**](/app/utilities-manage/rates).
2. Under **Utility Header & Emergency Contacts**, fill in **Utility / City Name**, the address and the phone numbers. They print on statements.
3. Under **Water & Sewer Rates**, enter **Water Rate ($ per divisor)** and **Water Unit Divisor**. With a divisor of 1000, the rate is the price per 1,000 units used.
4. Enter **Water Minimum Charge ($)**, **Sewer Rate ($ per divisor)**, **Sewer Unit Divisor** and **Sewer Min Charge ($)**. The water minimum is a floor. The sewer minimum is added as its own line on top of the sewer usage.
   If the city does not charge for water or sewer usage, check **A $0 water charge is correct** or **A $0 sewer charge is correct**. Otherwise usage with a rate and a minimum of $0 stops the billing.
5. Set **Default GL Account**, the accounting code put on utility bills.
6. For flat fees, select **+ Add Charge** under **Fixed Charges & Surcharges** and give each a description and amount.
7. If accounts outside the city pay different rates, go to **Rates Outside the City** and select **+ Enter Outside Rates**. Fill in the whole set: rates, minimums and fixed charges. Nothing is added from the regular rates.
8. Under **Late Fee & Property Tax Certification Rules (City-Specific)**, choose **Late Fee Calculation Mode**: **Percentage of unpaid balance**, **Flat dollar fee** or **Flat fee + percentage**. Then set **Late Penalty (%)**, **Flat Late Fee ($)** and **Grace Period (Days)**.
9. Set **Tax Cert Minimum Balance ($)**, **Tax Cert Admin Fee ($)** and **County Auditor / Treasurer Name**.
10. Under **Remittance Stub & Statement Notice**, fill in **Checks Payable To**, the remit address and **Statement Footer Banner**.
11. Select **Save Rates & Statement Settings**.

## What happens next

- New statements use these rates. Statements already created do not change.
- Accounts marked outside the city use the outside rates. [Mark them on the accounts screen](manage-utility-accounts.md). Late fees, contact details and the GL account are the same for everyone.
- Late fees added from now on use the new rule.
- Nobody is emailed.

The city's own rules decide what these values should be. DocketHall only applies what you enter.

## How to undo it

Enter the old values and save again. Bills made in the meantime keep the amounts they were made with. If you select **Remove Outside Rates** and save, accounts outside the city cannot be billed from meter readings until you enter new ones.

## If something goes wrong

- The page shows an error and **Try again**: the saved settings did not load. Retry before you save.
- A value is refused: rates and fees cannot be negative, the divisor must be above zero, and **Grace Period (Days)** can be at most 90.
- "Enter at least one rate, minimum or fixed charge for accounts outside the city": fill in the outside rates, or select **Remove Outside Rates**.
- "The water rate is $0" or "The sewer rate is $0" when you bill: enter the rate, or check the box that says a $0 charge is correct. Accounts outside the city have their own rates and boxes.
- Tiered water rates: this page has no fields for tiers.

## Related

- [Bill utility customers from meter readings](bill-utility-customers.md)
- [Apply utility late fees and prepare the tax roll](utility-late-fees-and-tax-roll.md)
