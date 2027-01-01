---
slug: set-up-a-new-city
title: Set up a new city
category: Administration
audience: admin
type: howto
sort_order: 200
routes: [preferences-general, modules, integrations, users, preferences-backup]
---

Work through this list once, in order, after DocketHall is installed. Each step links to a fuller guide.

## Who can do this

An administrator.

## Before you start

- DocketHall is installed and you can sign in as `admin`. See [Install, upgrade and back up the server](operate-dockethall.md).
- You have the city name, a logo, and the login for the email account that will send messages.
- You have a list of staff and council members with their email addresses.

## Steps

1. Change the first administrator password. Open your account menu and select **Change Password**. On a server shared by several cities, you are asked to do this when you first sign in.
2. Open [**General & Branding**](/app/preferences-general). Set the **City Title**, time zone, logo and footer. See [Set your city's name, logo and colors](city-branding.md).
3. Open [**Manage Modules**](/app/modules). Turn on only the programs your city runs. See [Turn modules and features on or off](turn-modules-on-and-off.md).
4. Open [**Email & Integrations**](/app/integrations). Set up outgoing email and send a test. See [Set up outgoing email](set-up-outgoing-email.md).
5. If you take payments online, see [Set up online payments](set-up-online-payments.md).
6. If staff sign in with Microsoft, see [Set up Microsoft 365 sign-in](single-sign-on.md).
7. Open [**Manage Users**](/app/users) and add your staff and council. See [Add and manage users](manage-users.md).
8. In each preferences screen for the modules you use, choose who gets email notices. No notice is emailed until someone is chosen. See [Emails DocketHall sends](emails-dockethall-sends.md).
9. Open [**Backup & Restore**](/app/preferences-backup). Set up backups and test a restore. See [Back up and restore](back-up-and-restore.md).
10. Open [**General & Branding**](/app/preferences-general) and select **Setup Wizard** to seed draft legal and accessibility pages. Review them under [**City Pages & Quick Links**](/app/pages-manage) before you publish.
11. Visit the public website while signed out and check what residents see.

## What happens next

Staff can start their work. The city readiness checklist, on the **Launch & Demo Setup** tab of [**Backup & Restore**](/app/preferences-backup), shows what is still missing. It also says when saved passwords and keys can no longer be read, and must be entered again.

## How to undo it

Every step can be changed later on the same screen. Turning a module off keeps its records.

## If something goes wrong

- A menu entry is missing: your menu may be set to **Simple**. Select **Full** in the side menu.
- A screen says a setting is managed by your hosting provider: ask them to make the change.
- For messages and their fixes, see [Error messages and what to do](error-messages.md).

## Related

- [Who can do what](roles-and-permissions.md)
- [Yearly and staff-turnover tasks](yearly-admin-tasks.md)
