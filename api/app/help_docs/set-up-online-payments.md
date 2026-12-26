---
slug: set-up-online-payments
title: Set up online payments
category: Administration
audience: admin
type: howto
sort_order: 220
routes: [integrations]
---

Let residents pay the city online, through Stripe or a payment page you already use.

## Who can do this

An administrator.

## Before you start

- A Stripe account, or the address of your payment provider's page.
- Try Stripe's test keys first. They start with `sk_test_`.

## Steps

1. Open [**Email & Integrations**](/app/integrations) and the **Payments (Stripe)** tab.
2. Enter the **Stripe Secret Key (sk_test_... or sk_live_...)** and choose the **Currency**.
3. In your Stripe account, add a webhook that points to the address shown in **Webhook Endpoint URL (for Stripe Dashboard)**. Choose the events `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `charge.dispute.created`, `charge.refunded`, `refund.failed` and `refund.updated`.
4. Copy Stripe's signing secret into **Webhook Signing Secret (whsec_..., required for online payments)**.
5. Check **Enable Stripe online payments for Permits and Facility Rentals**.
6. Select **Save & Validate Stripe**. It checks the key with Stripe, also when you leave the key field blank to keep the saved one.
7. Make a test payment before you use live keys.

If you do not use Stripe, enter your provider's page in **External Payment Portal URL (CPTeller / Hosted Checkout, optional)** and save. Residents are sent there to pay.

## What happens next

Residents see **Pay Online** on what they owe. Stripe payments are recorded when Stripe confirms them, and the payer is emailed a receipt when outgoing email is set up. Payments made on an outside page are not recorded automatically; record them yourself.

## How to undo it

Uncheck the enable box and save. Payments already made stay recorded. Refunds are made in your payment provider's system and recorded in DocketHall. Recording a refund sends no money back to a card. When a bill paid online has a refund recorded with **Card** as the method, administrators and billing staff see an action item until Stripe reports the refund or they dismiss it.

When a payer disputes a charge, or someone refunds a payment in Stripe, it is listed on the ledger screens as **Disputed and Refunded Payments**. A refund that fails or is canceled after it was recorded is listed there as **Refund failed**: the payer did not get the money, so repay them another way. DocketHall changes nothing by itself.

## If something goes wrong

- The card shows **Key Not Confirmed**: Stripe has not confirmed the key, or has rejected it. Administrators also see an action item. Select **Save & Validate Stripe**, or enter a new key. A key Stripe has never confirmed is checked when a resident first opens a page that offers card payment. Once Stripe rejects a key, residents are not offered card payment until one it accepts is saved.
- A paid bill still shows unpaid: check the webhook address, events and signing secret in Stripe.
- Disputes and refunds made in Stripe are not listed: add `charge.dispute.created` and `charge.refunded` to the webhook in Stripe. A webhook made for an earlier version does not have them. Each city needs a webhook at its own address.
- Failed refunds are not listed: add `refund.failed` and `refund.updated` to the webhook in Stripe.
- A payment cannot be matched to a bill: look for unapplied payments on the [**Statements & Ledger**](/app/utilities-manage/ledger), [**License & Other Fees**](/app/license-fees) or [**Citations Ledger**](/app/citations-manage) screen. DocketHall does not email you about these, so check after a problem is reported.

## Related

- [Record statuses](record-statuses.md)
- [Settings reference](settings-reference.md)
