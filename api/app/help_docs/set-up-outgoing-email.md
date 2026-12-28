---
slug: set-up-outgoing-email
title: Set up outgoing email
category: Administration
audience: admin
type: howto
sort_order: 215
routes: [integrations]
---

DocketHall sends no email until you connect a mail account.

## Who can do this

An administrator. On managed hosting, your hosting provider does this.

## Before you start

- The server name, port, username and password of the mail account. Some providers need an app password.
- The address messages should come from.

## Steps

1. Open [**Email & Integrations**](/app/integrations) and the **Outgoing Email (SMTP)** tab.
2. Enter the **SMTP Host**, **SMTP Port** and **Sender Email (From Address)**.
3. Enter the SMTP username and **SMTP Password / App Password** if your provider needs them. If you change the host, port or username, enter the password again.
4. Check **Enable outgoing email notifications**.
5. Select **Save Email Settings**.
6. Enter an address in **Test Email Recipient** and select **Send Test Email**.
7. Check that the message arrived.

## What happens next

Account, permit, payment and alert messages are sent. Staff notices go only to the people chosen on each preferences screen. See [Emails DocketHall sends](emails-dockethall-sends.md).

A message that fails is tried again up to six times over several hours. **Unsent Messages** lists the failures and has a **Retry** button.

The **Subscribers & Bulletins** tab lists residents who signed up for alerts. **Not confirmed** means that they never opened the link in the first email, so they get nothing yet. From there you can remove one, import addresses from a Mailchimp export using **Import Subscribers from Mailchimp CSV** (with **Preview CSV Import** and **Import Subscribers**), or send a bulletin with **Send Email Bulletin**, which first shows how many people get it. Choose **All Active DocketHall Users** as the audience to email every active user account.

## How to undo it

Select **Remove Email Config**, or uncheck the enable box and save. Sent messages cannot be recalled.

## If something goes wrong

- The test fails: check the host, port, username and password. Ask your mail provider whether SMTP sign-in is allowed.
- Messages arrive as junk: ask your IT provider to allow this server to send for your domain.
- Links in messages are wrong or missing, or password reset messages do not arrive: the website address (`APP_BASE_URL`) must be set on the server, for example `APP_BASE_URL=https://portal.example.gov ./scripts/deploy.sh`. While it is missing, administrators see a warning at the top of every screen and "The website address is not set" in [**Action Items**](/app/action-items).
- Messages could not be sent: administrators see how many in [**Action Items**](/app/action-items), with the latest reason. **Unsent Messages** lists them.

## Related

- [Emails DocketHall sends](emails-dockethall-sends.md)
- [Send data to other systems with webhooks](send-webhooks.md)
