---
slug: manage-spot-orders
title: Manage spot reservations
category: Calendar & Reservations
audience: staff
type: howto
sort_order: 770
routes: [spots]
---

Record paper applications, take payments for numbered spots, and cancel or refund them.

## Who can do this

Anyone with the **Manage Pick-a-Spot Reservations** permission, such as an association that runs the docks for the city. It opens nothing else of the calendar. Staff with the **Manage City Calendar, Events & Reservations** permission have it too. The **Pick-a-Spot Reservations** module must be turned on under [**Manage Modules**](/app/modules). Not every city has this module. If it is not listed there, ask whoever runs your server.

## Before you start

[A map and a season must be set up](set-up-spot-sales.md).

## Steps

1. Open [**Pick-a-Spot**](/app/spots) and select **Reservations**. Choose **Season or show** and **Map**.
2. To record a paper application, select the open spots. The form appears below the diagram. Fill in **Applicant name** and contact details, choose **Paid by** and enter the check or receipt number. For several spots, the **Same answers as** button copies the answers for the spot before. Check **The signed application and the payment are both in hand**, then select the **Record** button.
   To charge less than the usual price, enter **Reduced price per spot ($)** and why. Enter 0 for a free spot. Name the rule that allows it, and leave out private details such as income, because all staff who manage spots can read it.
3. For online buyers who chose to pay later, find them under **Awaiting payment**. Choose **Paid by**, enter the number and select **Record payment**. Select **Release** to put unpaid spots back on sale, or **Release all unpaid** to do so for everyone awaiting payment in that season or show. Both ask you to confirm.
4. In the reservations table, type a **Sticker / ticket #** if you issue one. It saves when you leave the box.
5. To cancel a spot, select **Cancel & refund**, or open the ⋯ menu beside it and select **Cancel only**. For a check or cash refund, enter the **Refund check number** or **Refund receipt number** in the box that opens, then select **Cancel and refund**. Every cancellation asks you to confirm, and says what becomes of the money and who is emailed.

6. While spots are kept for those who had them last season, **Renewals** lists them and says who has reserved again. Select **Email those who have not renewed** to remind the others. You are shown how many people that is before anything is sent.

## What happens next

- A recorded sale takes the spot at once and issues the permit, if the map has one. The applicant is emailed the confirmation, if you typed an email address.
- A buyer who paid later is emailed when you record their payment, if they gave an email address. Online buyers may give only a phone number.
- A buyer is emailed when you release their unpaid spots, if they gave an email address, and any file they sent is deleted. Files sent with orders that ran out are deleted a few days later.
- Someone who is still checking out is not listed under **Awaiting payment**. Their hold ends by itself, usually within an hour. They can ask for more time, up to two hours after they chose the spots.
- An online buyer who pays later first opens an emailed link, unless they are signed in with a confirmed address. If the city sends no email, their spots are kept without that check.
- A kept spot is held back only from online buyers. You can record it for anyone, so look under **Renewals** first.
- A card payment is refunded to the card. For check or cash, give the money back yourself.
- A cancelled spot's buyer is emailed if they gave an address: what was cancelled, any refund, and that the spot's permit is revoked. Otherwise tell them yourself.

## How to undo it

A cancellation or release cannot be undone. Sell the spot again if it is still free.

## If something goes wrong

- "One of those spots is not available" or "was just taken": choose another spot.
- "Enter the check number" or "Enter the refund check number or receipt": it is required.
- "Enter a phone number, such as 651-555-0100, or leave it empty": check the phone number.
- "Stripe could not refund the card": nothing was changed. Select **Cancel only** to free the spot, and give the money back another way.
- A card refund can also fail days later. It is then listed as **Refund failed** under **Disputed and Refunded Payments** on a ledger screen, for staff who manage billing. Repay the buyer another way.
- "This reservation can no longer be paid": the spot is gone or the order is closed.
- "Nothing was paid for this spot": it was free of charge. Select **Cancel only**.
- An online buyer should pay less: release their unpaid reservation, and record the sale yourself with the reduced price.

## Related

- [Set up numbered spot sales](set-up-spot-sales.md)
