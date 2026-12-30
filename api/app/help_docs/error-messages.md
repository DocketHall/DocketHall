---
slug: error-messages
title: Error messages and what to do
category: Reference
audience: all
type: overview
sort_order: 815
---

A red message stays until you close it, or until you correct the field it names, try again, or open another tab or page. A brown message means that your change was saved but something needs your attention. It stays until you close it.

Find the message you saw and follow the advice. If it is not listed, note what you were doing and tell city staff.

## Signing in and accounts

| Message | What to do |
| --- | --- |
| Invalid username or password | Check both, or [reset your password](reset-your-password.md) |
| Too many failed attempts | Wait the time shown, then try again |
| TOTP verification code required | Enter the code from your authenticator app |
| Invalid TOTP verification code | Check the clock on your phone and use the newest code |
| Not authenticated, or Your session has ended | [Sign in](sign-in.md) again |
| Password must be at least N characters | Use a longer password: 12 for staff and council, 8 for residents |
| Password is too common; choose a stronger password | Choose a less common password |
| Password cannot be only spaces or one character repeated | Choose a password with different characters |
| Password must not match username | Choose a different password |
| New password must differ from current password | Choose a new one |
| Choose your own password before you continue | Sign in to your workspace and replace the first or temporary password |
| Current password is incorrect | Retype it, or reset it |
| Invalid or expired password reset link | Request a new link |
| This password reset link has already been used. | Request a new link, unless you used it yourself |
| This password reset link has expired or no longer works. | Request a new link |
| This link is incomplete, was used already or has expired | Ask for the verification email again |
| Email address is already registered | Sign in, or reset the password |

## Two people, one record

| Message | What to do |
| --- | --- |
| This was changed after you opened it. Replace the other text with yours? | Read what the question says about the other text. **Cancel** saves nothing and keeps what you typed on the screen, so you can open the page in a second tab and compare. **Replace It** saves your text over the other one |

## Permission

| Message | What to do |
| --- | --- |
| Admin access required, or Insufficient permissions | Ask an administrator for access |
| Your account does not have the permission “…” | Ask an administrator to add the permission that the message names |
| Recent password confirmation required | Enter your password when asked |
| This setting is managed by your hosting provider | Contact the provider |
| Platform support sign-in is off on this server | For the hosting provider: set `PLATFORM_SUPPORT_TOTP_SECRET` on the server |
| A feature is disabled | An administrator can turn it on. See [modules](turn-modules-on-and-off.md) |

## Permits

| Message | What to do |
| --- | --- |
| Approve permit … anyway?, Issue permit … anyway? or Close permit … anyway? | The question lists what holds the permit back. Settle it first, or write a reason and go on. Only staff can read the reason |
| Required documents are missing | Add the listed documents |
| Review is not finished | Finish the listed review steps |
| A permit that must come first is not approved | Get the listed permits approved first |
| An escrow deposit of … has not been received | Record the deposit under **Fees & Escrow** |
| The contractor fails the compliance check | Fix the contractor's license or insurance record |
| A balance of … is unpaid | Record the payment |
| Waiting on approved As-Built drawing | Submit or approve the drawing. You cannot close the permit without it |
| This permit is revoked. Its status changes only when it is reinstated, with a reason | Reinstate the permit first |

## Bills

| Message | What to do |
| --- | --- |
| This bill was paid online. Record a refund instead of reopening it | Record a refund |
| This bill was paid on a later statement. Record a refund instead of reopening it | Record a refund on this bill |
| Refund amount exceeds amount paid | Enter a smaller amount |
| Only a full refund can also cancel the bill | Refund the full amount, or do not cancel |

## Files and images

| Message | What to do |
| --- | --- |
| "The file must be … MB or smaller" | Make the file smaller, or split it. The size that each box takes is written beside it |
| File is too large | Make the file smaller |
| Image dimensions exceed maximum allowed size | Reduce the picture's width and height |
| This PDF is damaged and cannot be opened | Save or export the PDF again, then add the new copy |
| This picture is damaged or too large to open | Save the picture again, or take a new, smaller photo |

## Administrator messages

| Message | What to do |
| --- | --- |
| APP_BASE_URL must be configured | Set the website address on the server |
| AI API key is not configured | Add the key. See [AI assistant](set-up-the-ai-assistant.md) |
| Daily AI spend limit reached | Wait a day or raise the cap |
| No email was sent | [Set up outgoing email](set-up-outgoing-email.md) |
| Cannot disable the last active administrator | Keep that account active |

Backup messages are listed in [Back up and restore](back-up-and-restore.md).
