---
slug: roles-and-permissions
title: Who can do what
category: Administration
audience: admin
type: overview
sort_order: 206
routes: [users]
---

Every account has a user type. The type sets the starting permissions. An administrator can add more under [**Manage Users**](/app/users).

## User types

| Type | Meant for |
| --- | --- |
| Admin | The person who runs the system. Can do everything. |
| Administrative Staff | Clerks and office staff who manage the city's records. |
| Non-Administrative Staff | Other employees and contract workers. |
| Council Member | Elected officials. |
| Applicant / Citizen | Residents and businesses. |
| Read-Only | People who only view the complaint log. |

## What each type starts with

A blank cell means no.

| Task | Admin | Administrative Staff | Council Member | Non-Administrative Staff | Applicant / Citizen | Read-Only |
| --- | --- | --- | --- | --- | --- | --- |
| Manage agendas | Yes | Yes | | | | |
| Propose agenda items | Yes | | Yes | | | |
| View final agendas in the workspace | Yes | Yes | Yes | Yes | | |
| Review permits | Yes | Yes | | | | |
| Apply for permits | Yes | Yes | | | Yes | |
| Report an issue | Yes | Yes | Yes | Yes | Yes | |
| View the complaint log | Yes | Yes | Yes | Yes | Yes | Yes |
| Investigate complaints and work orders | Yes | Yes | | | | |
| See who filed a confidential complaint | Yes | | | | | |
| Manage calendar, notices, directory, pages, forms, blog and photos | Yes | Yes | | | | |
| Manage City Code | Yes | Yes | | | | |
| Manage records and documents | Yes | Yes | | | | |
| Manage licensing, utilities and citations | Yes | Yes | | | | |
| Manage every kind of bill, payments and automatic late fees | Yes | Yes | | | | |
| Change city settings and branding | Yes | Yes | | | | |
| Verify residents' addresses | Yes | Yes | | | | |
| Manage users, modules, integrations and the audit log | Yes | | | | | |

## Positions

When you add a person, choose their job under **Position** and DocketHall fills in the type and permissions. Choose **Custom** to set them yourself. The Code Enforcement Officer position can also see who filed a confidential complaint, to follow up with them; the public never sees it. Department heads and treasurers can propose agenda items. For anyone else who needs to, check the box to propose agenda items under **Customize**.

## Good to know

- Administrative Staff do not see confidential complainant details unless an administrator grants it.
- Some screens in the settings area are for administrators only, even for staff who can change city settings. On [**Backup & Restore**](/app/preferences-backup), other staff see only the launch checklist.
- The permission for city branding and settings does not open bills or utility accounts. Give "Manage All Bills, Payments, Late Fees & Utility Accounts" for that, or the permission for one kind of bill.
- The staff assistant is for administrators, Administrative Staff, and Non-Administrative Staff who have at least one added permission. Council members use Ask City Hall, as residents do, unless an administrator gives them "Use the Staff Assistant (for Council Members)". The assistant then does only what their other permissions allow: it finds and quotes published packets and minutes, and can prepare a proposal for an agenda.
- Newsletters, personal access tokens and the MCP server are experimental and usually hidden. When they are on, only administrators start with them. Give others "Manage Newsletters, Digests & Group Emails", "Use Personal Access Tokens" or "Use MCP Server".
- Only administrators see the list of email alert subscribers.
- A permission for a module has no effect while that module is off.
- Give the fewest permissions that let a person do the job.

See [Add and manage users](manage-users.md).
