---
slug: send-webhooks
title: Send data to other systems with webhooks
category: Administration
audience: admin
type: howto
sort_order: 217
routes: [integrations]
---

A webhook tells another system when something happens in DocketHall, such as a new permit.

## Who can do this

An administrator. On managed hosting, your hosting provider does this.

## Before you start

- The web address of the other system that will receive the data.
- Someone who can check the signature on that system.

## Steps

1. Open [**Email & Integrations**](/app/integrations) and the **Webhooks** tab.
2. Enter an **Endpoint Name** and **Target URL**.
3. Choose the **Subscribed Events**.
4. Leave **Signing Secret (optional, auto-generated if blank)** blank to have one made.
5. Select **Add Outbound Webhook**.
6. Copy the secret. It is shown once.
7. Select **Send Test** and check that the other system received it.

## What happens next

DocketHall sends each chosen event. **Recent Deliveries** shows the results. Requests are signed in the `X-DocketHall-Signature-V2` header: an HMAC-SHA256 of the timestamp, a dot and the body. The receiver should reject signatures older than five minutes.

## How to undo it

Turn the endpoint off, or select **Delete** in its ⋯ menu. Data already sent stays with the other system.

## If something goes wrong

- Deliveries fail: check the address and that the other system is reachable from the internet.
- The signature does not match: make sure the receiver has the current secret.

## Related

- [Set up outgoing email](set-up-outgoing-email.md)
