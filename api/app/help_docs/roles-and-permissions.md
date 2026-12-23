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
| Non-Administrative Staff | Other employees who propose items and report issues. |
| Council Member | Elected officials. |
| Applicant / Citizen | Residents and businesses. |
| Read-Only | People who only view the complaint log. |

## What each type starts with

A blank cell means no.

| Task | Admin | Administrative Staff | Council Member and Non-Administrative Staff | Applicant / Citizen | Read-Only |
| --- | --- | --- | --- | --- | --- |
| Manage agendas | Yes | Yes | | | |
| Propose agenda items and view final agendas | Yes | | Yes | | |
| Review permits | Yes | Yes | | | |
| Apply for permits | Yes | Yes | | Yes | |
| Report an issue | Yes | Yes | Yes | Yes | |
| View the complaint log | Yes | Yes | Yes | Yes | Yes |
| Investigate complaints and work orders | Yes | Yes | | | |
| See who filed a confidential complaint | Yes | | | | |
| Manage calendar, notices, directory, pages, forms, blog and photos | Yes | Yes | | | |
| Manage City Code | Yes | Yes | | | |
| Manage records and documents | Yes | Yes | | | |
| Manage licensing, utilities and citations | Yes | Yes | | | |
| Change city settings and branding | Yes | Yes | | | |
| Manage users, modules, integrations and the audit log | Yes | | | | |

## Good to know

- Administrative Staff do not see confidential complainant details unless an administrator grants it.
- Some screens in the settings area are for administrators only, even for staff who can change city settings. On [**Backup & Restore**](/app/preferences-backup), other staff see only the launch checklist.
- A permission for a module has no effect while that module is off.
- Give the fewest permissions that let a person do the job.

See [Add and manage users](manage-users.md).
