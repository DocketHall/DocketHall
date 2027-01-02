# Spot reservations: design

Status: built, as a module of its own: `api/app/modules/spots/` and `web/src/modules/spots/`. A city has it once it
is given to it with `python -m app.city_modules give spots --city <slug>`. Staff screens are under Pick-a-Spot, and
residents find it on the Reservations & Rentals page.

## Goal

A resident picks a particular numbered thing from a diagram, pays for it, and
holds it for a period. The same code serves boat rack slots, picnic pavilions
and concert seats. What differs between cities is data, not code.

## Model

| Table | One row is | Holds |
|---|---|---|
| `spot_maps` | A diagram (a beach, a park, a venue) | Name, description, linked permit type (optional), active flag, pictures above and below, how groups are drawn |
| `spot_groups` | A rack, area or section | Label, diagram row and column, price override |
| `spots` | One bookable thing | Label, row and column in its group, blocked flag |
| `spot_periods` | What is on sale | Sales open and close, use starts, use ends, price, hold minutes, application fields, waiver text, attachment required |
| `spot_orders` | One checkout | Contact details, total, payment status, hold expiry |
| `spot_waitlist` | One person who waits for a spot on a map | Contact details, the day they joined, the spot offered to them |
| `spot_bookings` | One spot for one period | Order, answers to the application fields, sticker or ticket number, status, permit (optional) |

- A period attaches to one or more maps.
- A season, a day, a time slot and a single show are all periods with a start
  and an end.
- Spot labels are unique within a map, not across maps.
- An exclusion constraint (`btree_gist`) on spot and time range stops two
  active bookings of one spot from overlapping.

## Public flow

1. Choose a map and period. Each spot shows as open or taken. No names are
   shown.
2. Select up to 10 spots.
3. Checkout holds the spots for the period's hold time (default 10 minutes).
4. Fill in the application fields for each spot, accept the waiver, attach any
   required document. Then check the spots, dates and total, and pay.
5. Payment confirms the bookings. An unpaid hold expires and frees the spots.

### Time to finish

The page shows the time left and announces when it is nearly gone. The buyer can ask for more time: each request
starts the period's hold time again (30 minutes while the emailed link is waiting). However often they ask, a hold
cannot be extended more than two hours after the spots were chosen (`queries.MAX_HOLD`); only a card checkout started
before then may finish its 33 minutes. With the default 10 minutes that allows at least ten requests, which WCAG 2.2.1 asks for, and it
still gives everyone else a turn. Sending the application leaves at least five minutes to check the order. If the time
does run out, the page keeps what was typed and selects the same spots again if they are free, but they are not
reserved for that buyer.

## Paying later

A period may give buyers a number of days to pay by check or in person, with
its own instructions on where to do that. It works without Stripe. The buyer
finishes the application online and the spots are kept until the end of the last
day. Staff record the payment, which confirms the bookings and issues any
permits. If nothing arrives, the spots go back on sale; staff can also release
them sooner, one at a time or all of a period at once.

Starting checkout extends the hold to 33 minutes, because a Stripe session
cannot expire sooner than 30. That way nobody pays for a spot that went back on
sale. A payment that arrives for a spot that is gone is listed for staff as an
unapplied payment.

Only a buyer who can be reached keeps spots for days. A buyer signed in with that
confirmed address keeps them at once. Anyone else is emailed a link and has up to
30 minutes to open it. A city without a mail server cannot ask, so there the spots
are kept without a link, at most 20 for each internet address.

An online buyer gives an email address or a phone number. An email address is required when the period can be paid for
later and the city sends mail, because the link depends on it.

An online order holds at most 10 spots, and one mailbox can have three unpaid
orders at once, as can one phone number given without an email address. Staff may
record up to 50 spots in an order. One internet address can hold 60 unpaid spots at once. That is high on purpose: many buyers may share an
address when sales open. A spot stops counting once it is paid for, released, or
kept for a buyer who confirmed their email. Buyers can order again, so there is no
limit on what they own.

Sales open at a set date and time in the city's time zone (default 8:00 a.m.).
Spots go first come, first served. They stay on sale until sales close, or until
the use period ends if no closing time is set, at full price. Whoever holds spots when
sales close can still finish, by card or by opening the emailed link. Staff can record
sales at any time.

## Renewals

A period may name an earlier one whose holders can have the same spots again (`renewals_from_id`), until a day
(`renewals_until`). Until then a spot with a confirmed booking in the earlier period is shown as kept, and only somebody
signed in with the confirmed email address of that order can reserve it. Spots nobody had are on sale to everyone
meanwhile. Staff can sell a kept spot to anyone. With `renewals_most_seasons`, nothing is kept for somebody who had the
spot that many seasons in a row, counted back through the periods by email address. See `renewals.py`.

## Waiting lists

A map may have a waiting list (`spot_maps.waitlist` says who can join, `spot_waitlist` holds the people). It belongs to
the map and not to a season, because people wait for years. While anybody waits, every free spot of the map is kept from
online buyers. Staff offer a spot to a person, which keeps it for their email address until a day, in the same way as a
renewal (`renewals.kept_spots`). A confirmed order takes its buyer off the list. See `waitlist.py`.

## Staff

- **Layout editor:** add a group, set rows and columns, number the spots, and
  move the group around the diagram with arrow buttons. Select a spot to block
  it.
- **Occupancy view:** the same diagram with holder, payment and sticker number.
- **Counter and mail sales:** staff enter a booking for a paper application and
  record the check number. A paper application takes the spot only when both it
  and the payment are in hand.
- **Cancel and refund:** cancels the booking, frees the spot and returns a card
  payment through Stripe. A check refund is recorded with its reference.

## Permits

A map may name a permit type. Each paid booking then issues one permit of that
type, expiring on the period's end date. This overrides the type's own
expiration rule: a `calendar_year` permit bought in December would otherwise
expire before the next season starts.

Without a permit type, the booking is the only record.

Choosing, changing or removing a map's permit type needs `permits.manage`, because
each sale then issues the permit without a review. Staff with only
`spots.manage` sell spots on a map whose type was chosen for them.

A permit type named by an active map is sold only through the map. New
applications, draft submissions, renewals and the assistant refuse it and point
to the map, and it is left out of upcoming renewals. Permits already issued
stay in the permit lists and reports.

## Fitting concert tickets

Built in the first release: multi-spot checkout, short holds, price by group,
one-off periods, and application fields that can be empty.

Left for later: printable tickets, door check-in, and drawing performance for
venues with many hundreds of seats.

## Code layout

- A module of its own (`spots`), given to particular cities. Its permission is `spots.manage`, which `calendar.manage` includes. An association that runs the docks can have it alone.
- New tables. `reservable_facilities` and `facility_reservations` are unchanged.
- Tables are added to the module's backup list.
- Payments gain a `spot_order` item type.
- The diagram is also offered as a list, and every spot is a labelled button, so
  it works by keyboard and screen reader and does not rely on colour.
- Attachments are private files, readable only by staff with the permission. They
  are deleted when an order is released, and by a daily job three days after an
  unpaid order ran out, when a card payment can no longer arrive for it.

## City data

Maps, layouts, dates, prices, waiver text and application fields are entered
into the city's database through the staff screens or API. None of it belongs in
this repository. Tests and demo seeds use a made-up city.

Each year's period is created by copying the previous one and moving the dates.

## Not included

- Removal or late fees.
- Proration.
- Importing layouts from a spreadsheet.
- Showing spot permits under the buyer's "My Permits" (buyers need no account).

## Before going live

Card payments need Stripe configured for the city, including the webhook
signing secret. Without it, turn on paying later.
