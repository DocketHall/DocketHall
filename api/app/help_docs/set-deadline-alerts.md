---
slug: set-deadline-alerts
title: Set deadline alerts and escalations
category: Administration
audience: admin
type: howto
sort_order: 228
routes: [sla-rules]
---

Get warned before records requests, service requests and permit reviews run late.

## Who can do this

Staff with permission to manage city settings, including administrators.

## Before you start

- Outgoing email is set up. See [Set up outgoing email](set-up-outgoing-email.md).
- You know the time limits your city follows. The starting numbers are examples, not legal advice. Check the deadlines that apply to you.

## Steps

1. Open [**SLA & Escalations**](/app/sla-rules).
2. Select the **SLA Rules** tab.
3. For each rule, set **Target (Calendar Days)** and **Warning Window (Days Before)**. The window must be shorter than the target, or every new item would start as a warning. **Permit Decision Deadline** has no target here: its days are set on each category under [**Permit Preferences**](/app/preferences-permits).
4. Add **Manager Escalation Emails** if someone should be told.
5. Leave **Enabled** and **Auto-escalate** checked for rules you want to run, then select **Save**. Each rule is saved on its own.
6. Under **Digest Recipients**, choose who gets the **Daily escalation digest**, and select **Save Notification Routing**. The digest is sent by email only.
7. On the **Active Alerts** tab, check the list. Select **Open** to go to a record.

## What happens next

Each day DocketHall emails the list of items that are late or close to late. **Send Escalation Digest Now** sends it at once, after it shows how many people get it. A record's own due date is used when it has one.

## How to undo it

Uncheck **Enabled** on a rule, or remove the recipients, and save.

## If something goes wrong

- "Enter the target in days" or "Enter how many days before the target to warn": a number was left blank. For no early warning, enter 0.
- "No email was sent": set up outgoing email and check the recipients.
- "No active SLA alerts to escalate": nothing is late or close to late.
- A message says a digest was sent recently: wait five minutes. A digest that went to nobody does not count.

## Related

- [Emails DocketHall sends](emails-dockethall-sends.md)
- [Settings reference](settings-reference.md)
