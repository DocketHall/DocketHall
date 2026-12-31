---
slug: permits-guide
title: Permits and licensing
category: Permits & Licensing
audience: all
sort_order: 40
routes: [permits-review, preferences-permits, my-permits, permits-apply]
---

How permits work for people who apply and for staff who review.

## Applying

See [Apply for a permit](apply-for-a-permit.md). Track your applications, messages, inspections and payments under [**My Permits**](/app/my-permits).

## Reviewing (staff)

- [**Permit Review Queue**](/app/permits-review) is where staff assign reviewers, work through review steps and inspections, message applicants, record payments, and issue or close permits.
- [**Permit Preferences**](/app/preferences-permits) holds the permit types, uses, fees and required fields.

## Bringing in past permits

An administrator can send a spreadsheet (CSV file) to the past-permit import. It has no screen. The first answer is a question that says how many rows would be added, and nothing is saved. Send the file again with the header `X-Confirmed: {"permits.import": {"seen": "…"}}`, with the `seen` value of that question. Each row needs `applicant_name` or `property_address`. In the `status` column write `submitted`, `under_review`, `needs_info`, `approved`, `issued`, `denied`, `closed`, `revoked`, `withdrawn`, `expired` or `cancelled`. In `payment_status` write `unpaid`, `paid`, `waived` or `refunded`, and in `permit_kind` write `construction` or `annual_license`. A blank `status` means `closed` and a blank `permit_kind` means `construction`. A blank `payment_status` means `paid` when the row has a fee in `fee_amount`, and `unpaid` when it has none. A paid row records a payment of that fee, dated the day of the import, so write the amount as one plain figure, such as $150.00. A row that says `paid` without one is reported and left out, as is a row with a blank `payment_status` and a fee written any other way. A row with any other word in one of these three columns is reported and left out. So is a row with more than 500 characters in `fee_amount`. A `revoked` row must say why in the `revocation_reason` column, which the permit's holder can read; without it the row is reported and left out. So is a `draft` row: a draft is an application that its applicant has not finished. Only a permit imported as `issued` or `closed` gets an issue date, which is the day of the import.
