---
slug: manage-utility-accounts
title: Manage utility accounts and transfers
category: Utilities & Citations
audience: staff
type: howto
sort_order: 620
routes: [utilities-manage/accounts]
---

Create a utility account, approve a resident's application, or move service to a new resident when a property changes hands.

## Who can do this

Staff with the **Manage Utility Accounts & Billing Statements** permission. The utility billing module must be turned on under [**Manage Modules**](/app/modules).

## Before you start

- Have the account number, name, service address and meter ID.
- For a transfer, have the final meter reading and its date.

## Steps

Open [**Accounts & Transfers**](/app/utilities-manage/accounts). Search by account number, customer, meter ID, parcel or address.

To create an account:

1. Select **+ New Utility Account**.
2. Fill in **Account #**, **Customer / Resident Name** and **Service Address**. Add **Email**, **Water Meter ID**, **Parcel ID** and **Starting Meter Read** if you know them.
3. Select **Create Account**.

To approve an application:

1. In the status list, choose **Pending Applications**.
2. Check the address and meter ID, then select **Approve**.
3. If an active account already uses that meter or address, read the message. Select **Close it and approve** only if the earlier customer has left.

To transfer service to a new resident:

1. Select **Transfer** on the active account.
2. Enter **New Resident Name**, and **New Resident Email** if you have it. Leave **New Account # (optional)** blank to have one made.
3. Enter **Final Meter Read**, **Final Read Date** and any **Transfer Notes**.
4. Select **Complete Account Transfer**.

## What happens next

- An approved account becomes active. The applicant is not emailed, so tell them.
- One person can have ten applications waiting, three of them for the same address. Several people may apply for one address, so compare them before you approve one.
- A transfer closes the old account and opens a new active one with a zero balance. The unpaid balance stays with the old account.
- A transfer does not create a final bill. Bill the final usage yourself if your city does that.

## How to undo it

This screen cannot edit, delete, reopen or decline an account. Check the details before you create, approve or transfer. Ask an administrator for help with a mistake.

## If something goes wrong

- "Account ... already exists": use another number, or search for the existing account with **All Statuses** selected.
- "has an unpaid balance": the earlier account still owes money. Closing it leaves that balance owed.
- "Source account is already closed": find the current account for the address.

## Related

- [Bill utility customers from meter readings](bill-utility-customers.md)
- [Find utility statements and record payments](utility-statements-and-payments.md)
