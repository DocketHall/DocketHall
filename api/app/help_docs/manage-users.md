---
slug: manage-users
title: Add and manage users
category: Administration
audience: admin
type: howto
sort_order: 205
routes: [users]
---

Give each person their own account, with only the access they need.

## Who can do this

An administrator.

## Before you start

- You have the person's email address.
- You know their job. See [Who can do what](roles-and-permissions.md).

## Steps

1. Open [**Manage Users**](/app/users).
2. Select **Add User**.
3. Enter the email address, and if you like the name and department.
4. Choose their job under **Position**, and read the list of what they will be able to do. Code Enforcement Officer is the only position that can see who filed a complaint. To give that to someone else, check **View Confidential Complainant Identity & Private Data** for them.
5. To change that, open **Customize**, then choose the **User Type** and any **Additional Module Permissions**.
6. Select **Create User**.
7. Read the message at the top. It says whether an invitation was emailed. If none was, copy the temporary password, which is shown only once, and give it to the person in a safe way.

## What happens next

If email is set up and the account has an email address, the person gets an invitation with a link to choose their password. The link works for 3 days and also confirms their address. After that they can use **Forgot password?** on the sign-in page. If they sign in with the temporary password instead, DocketHall shows **Choose Your Own Password**. They cannot do anything else until they have. Someone who signs in with Microsoft 365 instead is not asked, and the temporary password stops working.

The **Status** column shows each person's last sign-in. Creating an account on the public website counts as one.

To change access later, use **Edit Grants** in the list and choose a **Position**, or pick another type in the **User Type** column and press **Change**. Permissions included in the person's role are already checked. If you have changed permissions by hand, choosing a **Position** replaces them, and DocketHall asks first. Changing the type removes extra permissions.

The Actions menu in each row offers these:

- **Reset Password**: signs the person out and shows a new temporary password once. They choose their own at the next sign-in.
- **Disable**: signs the person out at once and blocks sign-in. **Enable** reverses it.
- **Send Verification Email**: asks the person to confirm their email address.

If the server has experimental features turned on, the **Access Tokens** tab lists the personal access tokens that people made for scripts and other programs. You can revoke any of them there. Disabling an account or resetting its password also revokes its tokens.

The **Two-Factor Sign-In** tab turns on a second sign-in code for your own administrator account. You need an authenticator app. Other staff turn it on for themselves under [**My Account**](/app/my-account). Ask everyone who handles payments or settings to do so.

If you change somebody's email address, they sign in with the new one from then on. The old one no longer works, and nobody else can use it for an account when it was also their username.

## How to undo it

Disable an account instead of deleting it when someone leaves. **Delete** cannot be undone.

## If something goes wrong

- "Email address is already registered": the person already has an account. Search the list.
- You cannot create another administrator: the app has no way to do this.
- DocketHall asks for your password again: this protects sensitive changes. Enter it to go on. With **Confirm with Microsoft 365**, you confirm in a new tab, then come back and select **Continue**. What you typed stays.

## Related

- [Who can do what](roles-and-permissions.md)
- [Yearly and staff-turnover tasks](yearly-admin-tasks.md)
- [Set up Microsoft 365 sign-in](single-sign-on.md)
