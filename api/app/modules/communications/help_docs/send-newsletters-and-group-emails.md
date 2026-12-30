---
slug: send-newsletters-and-group-emails
title: Send newsletters and group emails
category: Website & Communications
audience: staff
type: howto
sort_order: 190
module: communications
routes: [newsletters-manage]
---

Use **Newsletters & Groups** to email mailing list members and DocketHall groups together, or to compose branded weekly digests for the public archive.

## Who can do this

Staff with the **Manage Newsletters, Digests & Group Emails** permission, or an administrator. The feature **Newsletters, Digests & Group Emails** is experimental and off at first. An administrator can turn it on under [**Manage Modules**](/app/modules), but only if whoever runs your server allows experimental features. If it is not listed there, ask them.

Staff can email the mailing list of a module they manage, such as News, Notices & Bids for someone who manages notices. Only an administrator can email **All Active Subscribers** or a DocketHall group (all users, a role, a board, or a department), so those choices appear only for administrators. Only an administrator can import subscribers.

## Before you start

- Outgoing email must be set up. See [Set up outgoing email](set-up-outgoing-email.md).

## Steps

1. Open [**Newsletters & Groups**](/app/newsletters-manage).
2. On the **Send Email** tab, select one or more checkboxes under **Mailing Lists** and **DocketHall Groups**. **All Active Subscribers** starts checked. Clear it unless you mean to email everyone.
3. Enter the **Subject**, **Message**, and an optional link.
4. Select **Send Email** and confirm the recipient count. Duplicate addresses across selected lists and groups only receive one email.

### Send a weekly digest

1. Open the **Weekly Digests** tab.
2. Under **Create New Digest Draft**, choose your **Mailing Lists** and **DocketHall Groups**, clear **All Active Subscribers** unless you want it, set the **Start Date** and **End Date**, and select **Create Digest Draft**.
3. Add announcements, events, meetings, or notes and select **Save Draft**. Save again after every change, also to the lists: only the saved draft is sent.
4. Select **Send Test Email** to preview the message in your own inbox.
5. Select **Send Digest** and confirm the recipient count.

### Import subscribers from Mailchimp

1. Open the **Import CSV** tab and choose the topic and the Mailchimp export CSV. The file needs an "Email Address" or "Email" column. Contacts it marks as unsubscribed or cleaned are left out.
2. Select **Preview CSV Import** to see how many addresses would be added.
3. Check the box to confirm that everyone in the file agreed to get these emails, then select **Import Subscribers** and confirm.

Imported addresses become active subscribers right away. Unlike people who sign up on the website, they are not sent a confirmation email first. Someone who already unsubscribed from the topic is not added back.

## What happens next

Messages are queued for delivery. Sent weekly digests are saved and linked with **View Archive**, a public page that subscribers can open in their browser. A digest sent only to DocketHall groups is for staff, so it is not published to the public archive and its emails have no browser link.

## How to undo it

Draft digests can be edited before sending. Sent emails and digests cannot be recalled.

## If something goes wrong

- Outgoing email is not set up: ask an administrator to configure SMTP under **Email & Integrations**.
- No email addresses found: check that the selected mailing list has active subscribers or that the selected group has members with email addresses.
- Told to wait a while: each person can send five emails or digests, and ten test emails, in ten minutes. Wait, then try again.

## Related

- [Set up outgoing email](set-up-outgoing-email.md)
