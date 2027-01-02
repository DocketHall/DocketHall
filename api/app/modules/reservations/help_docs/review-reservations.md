---
slug: review-reservations
title: Review reservations and rentals
category: Calendar & Reservations
audience: staff
type: howto
sort_order: 780
routes: [calendar-manage/reservations]
---

Approve or decline requests to rent a facility and keep track of payment.

## Who can do this

Staff with the **Manage City Calendar, Events & Reservations** permission. The reservations and rentals module must be turned on under [**Manage Modules**](/app/modules), with the **Municipal Facility Reservations** feature.

## Before you start

[Facilities must be set up](set-up-reservable-facilities.md).

## Steps

1. Open [**Reservations & Rentals**](/app/calendar-manage/reservations). Use the status list to show **Pending** requests.
2. Read the facility, date, time, requester and notes. If the renter accepted an agreement, **Rental Agreement** in the ⋯ menu shows the text and the time. A request that staff entered may have none, so have the renter sign on paper.
3. Select **Approve**, or open the ⋯ menu and select **Decline**. Declining asks first. To write to the requester with your decision, open the ⋯ menu instead, select **Edit or Write to Renter**, choose the **Decision** and write the message.
4. When money arrives, set the payment list to **Paid**, or **Waived** if the city does not charge. Check the amount in the question before you confirm.
5. To change the **Fee Amount** or the **Refundable Deposit**, or to add a note, open the menu at the end of the row and select **Edit or Write to Renter**. The row shows how the fee was worked out, until you change it.
6. To cancel a booking, choose **Cancel Reservation** from the same menu, check the details and confirm. A fee marked **Paid** cannot be changed. Set the payment list to **Unpaid** first, and only if the money was not received. To give the requester a reason, use **Edit or Write to Renter**. The question says whether the person will be emailed. If it says to tell them yourself, do so.
7. After the event, choose **Deposit to return** in the status list. It shows the rentals that are over, with a paid deposit that the city still has. Give the money back yourself. Then open the ⋯ menu, select **Record Deposit**, and enter the **Amount given back** and the **Check or receipt number**. If the city keeps some or all of it, write why. The renter reads the reason.

## What happens next

- When the status changes, the requester is emailed, if email is set up. The email includes your **Message to the renter**. It never includes **Staff Notes**: only staff see those. An approval with a fee still to pay says how to pay it: online, if the city takes payment online, or through City Hall.
- Setting the payment to **Paid** emails the requester a receipt. **Waived**, **Unpaid** and a changed fee send no email.
- Recording a deposit emails the renter what was given back and why money was kept. The payment report no longer counts what was given back as collected. DocketHall moves no money.
- A **Pending** request holds its date: the public calendar shows the day as Pending, without a name, and nobody else can ask for it. Decline requests you will not accept, so the day opens again. The exception is a row that says "This request does not hold the date", because the contact details were not verified.
- **Waiting for Email Confirmation** means the requester has not confirmed their email yet. The request does not hold the date.
- Payment changes and approvals save at once, and the message afterwards says whether the requester was emailed. Declining and cancelling ask first.

## How to undo it

To bring back a declined or cancelled reservation, open the ⋯ menu and choose **Restore as Pending** or **Restore as Approved**. It goes back to the status it had before, and the requester is emailed. A restored **Pending** request still waits for your decision. Restoring is refused when someone else has asked for the time meanwhile. Emails cannot be recalled. **Delete**, in the same menu, removes a reservation for good. It asks first, and the requester of one still to come is emailed that it is cancelled.

To correct a deposit, open the ⋯ menu, select **Undo Deposit Record**, and record it again. Undoing sends no email.

## If something goes wrong

- "That day is a federal holiday": city offices may be closed. Approve only if the facility can be used then. Residents are not stopped from asking.
- "RES-… also asks for this time": another request is waiting for some or all of the same hours. Compare the two before you approve. **Approve** asks you to write why you approve it all the same. The reason goes in the audit log. It does the same when a meeting that day has no **Meeting Location**. Then decline the other request, because it can no longer be approved.
- "Cannot approve": another booking, or a city meeting or event, takes that time. Decline this one or contact the requester.
- A red **Overlaps** line on a row: a meeting or event was scheduled over that request or booking. Contact the requester, or move the event.
- A red line saying a meeting "meets that day, and no Meeting Location is set": check where it meets before you approve. Then set **Meeting Location** in the agenda preferences.
- "Cannot delete a paid reservation": cancel it instead.
- "This fee is marked paid": the amount stays what was received. Refund the difference, or collect it, outside DocketHall, and write it in the staff notes.
- "It is recorded what became of the deposit": undo the deposit record before you mark the fee as not paid.

## Related

- [Set up reservable facilities](set-up-reservable-facilities.md)
