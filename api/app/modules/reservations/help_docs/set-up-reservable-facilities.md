---
slug: set-up-reservable-facilities
title: Set up reservable facilities
category: Calendar & Reservations
audience: staff
type: howto
sort_order: 760
routes: [preferences-calendar]
---

Add the halls, pavilions and other spaces residents can ask to reserve, with their fees.

## Who can do this

Staff with the **Manage City Calendar, Events & Reservations** permission. The reservations and rentals module must be turned on under [**Manage Modules**](/app/modules), with the **Municipal Facility Reservations** feature.

## Before you start

Have the city's rental fees, deposit, capacity and rules.

## Steps

1. Open [**Calendar & Rental Settings**](/app/preferences-calendar).
2. Under **Reservable Facilities**, enter **Facility Name** and **Daily Fee**.
3. Add **Hourly Fee (opt.)** to allow hourly rental, and choose what **Part of an Hour** costs. Add **Deposit (opt.)**, which you give back, **Capacity (optional)**, **Description** and **Rental Rules / Notes**.
4. If renters must sign an agreement, put its text in **Rental Agreement (optional)**. Nobody can send a request on the public page without accepting it.
5. Select **Add Reservable Facility**.
6. In the facility's ⋯ menu, select **View page** to check the public page, or **Copy link** to share it.
7. To change a fee later, type in its box in the table. It saves when you leave the box.
8. Under **Reservation Email Notifications**, choose who is told about **New Facility Reservation Request**, then save.

## What happens next

Nobody can rent a facility while the city uses it. A calendar event is at a facility when its **Location** is the facility's name, on its own or as one part before or after a comma or brackets, such as "Town Hall (12 Oak Street)". Council and board meetings count too, at the **Meeting Location** in the agenda preferences. While **Meeting Location** is blank, residents can still ask for any facility on a meeting day. Staff are warned on the request, and the notification bell asks for the location. An event with no start time takes the whole day. With a start but no end time, it takes three hours.

- Active facilities can be requested on the [public reservation page](/reserve).
- Without an hourly fee, a facility rents only by the full day.
- An hourly fee is an amount for each hour, such as $25, or a formula, such as $150 + $100 per hour. Under it, the table shows what some lengths of time cost. Check them.
- With **Charge for that part**, 2 hours 30 minutes cost two and a half hours. With **Charge a whole hour**, they cost three.
- Some hours never cost more than the full day.
- Each request keeps the agreement as the renter accepted it, with the time. If you change the text, only later requests get the new one.
- New fees apply to new requests. A request keeps the fee it was given.

A formula can add, subtract, multiply and divide, and use brackets. It can also use:

- "per hour" or "hours": $150 + $100 per hour, or $150 + $100 × (hours - 2) for a price that covers two hours
- "min" and "max", the smaller or larger of two amounts: max($50, $20 per hour) charges at least $50
- "round_up", for whole steps: $40 × round_up(hours / 4) charges $40 for each four hours begun

A daily fee cannot use hours. DocketHall refuses a formula that it cannot read, or that comes to less than nothing for some length of time, and says why.

## How to undo it

To change the name, description, capacity, rules or agreement, select **Edit** in the ⋯ menu, then **Save Facility**. Fees are changed in the table. Select **Hide** to stop new requests, and **Enable** to restore. **Delete**, in the ⋯ menu, also deletes the facility's reservations. It first says how many there are and how many are still to come. Everyone with a reservation still to come is emailed that it is cancelled, if they gave an address. It is refused if any is paid.

## If something goes wrong

- "Facility ... already exists": use a different name.
- A fee is refused: the box keeps your text with the reason under it. A daily fee cannot hold an hourly rate, so put that in **Hourly Fee (opt.)**. Words such as "members half price" belong in **Rental Rules / Notes**.
- "Enter how many people fit as a whole number": type the capacity in digits only, or leave it empty.
- "Cannot delete a facility with paid reservations": hide it instead.

## Related

- [Review reservations and rentals](review-reservations.md)
