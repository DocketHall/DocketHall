---
slug: single-sign-on
title: Set up Microsoft 365 sign-in
category: Administration
audience: admin
type: howto
sort_order: 208
routes: [integrations]
---

Let people sign in with their Microsoft 365 work account.

## Who can do this

An administrator. On managed hosting, your hosting provider does this.

## Before you start

- Someone who can register an app in Microsoft Entra ID.
- The website address is set on the server (`APP_BASE_URL`). See [Install, upgrade and back up the server](operate-dockethall.md).
- The email domains your city uses.

## Steps

1. Open [**Email & Integrations**](/app/integrations) and the **Microsoft 365 SSO** tab.
2. Copy the **Azure Redirect URI:** shown there.
3. In Entra ID, register an app with that redirect address and create a client secret.
4. Back in DocketHall, enter the **Entra Tenant ID**, **Application (Client) ID** and **Client Secret**.
5. Enter your domains in **Allowed Email Domains (comma-separated; required to create accounts automatically)**.
6. Leave **Auto-provision new accounts for verified domain logins** unchecked unless you want new accounts created at first sign-in. If you check it, choose the **Default Role for Auto-Provisioned Users**.
7. Check the box that turns on sign-in with Microsoft.
8. Select **Save Microsoft 365 SSO**.
9. Sign out in a private window and try it.

## What happens next

A sign-in button for Microsoft appears on the sign-in screen. An existing account with the same verified email address is used.

If new accounts are created automatically, and somebody had registered a resident account with that address without ever verifying it, the address moves to the new account. The resident account stays, without an email address. The activity log records it.

## How to undo it

Uncheck the box and save, or select **Remove**. Make sure people have a password first.

## If something goes wrong

- "APP_BASE_URL must be configured for Microsoft 365 SSO": set the website address on the server.
- "Email domain is not permitted for SSO" (the message names the domain): add the domain to the list.
- "Account is disabled": enable the account under [**Manage Users**](/app/users).
- "Microsoft 365 verification failed": check the tenant ID, client ID and secret. Secrets expire in Entra ID.

## Related

- [Add and manage users](manage-users.md)
- [Error messages and what to do](error-messages.md)
