# Positions and the propose permission: design

Status: built. Users → Add User and Edit Grants.

## Goal

An administrator who does not know role-based access control can give each
person the right access by naming their job. Proposing an agenda item is a
permission of its own, so it is not handed to every outside worker who needs a
staff account.

## Proposing and viewing agendas

`agendas.submit` used to mean both "propose an item" and "open finalized agendas
in the workspace", and every Non-Administrative Staff account had it.

| Permission | Allows | Comes with |
|---|---|---|
| `agendas.view` | Finalized agendas, their packets, minutes and attachments | Council Member, Non-Administrative Staff |
| `agendas.submit` | Proposing items, and editing one's own pending proposals | Council Member |

- `agendas.submit` includes `agendas.view`: someone who proposes for a meeting
  can read it. `effective_permissions` adds it.
- `agendas.manage` is unchanged. It already allows everything here.
- `agendas.own_boards` allows managing the agendas of the boards that agenda staff
  choose for the person, and includes `agendas.view`. By itself it opens no agenda.
- Non-Administrative Staff keep reading finalized agendas and no longer propose
  unless granted `agendas.submit`.

There is no migration. No installation is in production, so existing
Non-Administrative Staff accounts are regranted by hand if they should propose.
This includes accounts created by single sign-on, whose default type is
Non-Administrative Staff.

## 311 and code enforcement

`complaints.manage` used to open all of 311. It is now four permissions:

| Permission | Allows |
|---|---|
| `complaints.manage` | Investigating complaints, reinspections and notices |
| `complaints.work_orders` | Work orders and assets |
| `complaints.delete` | Deleting a record for good, with the permission for that record |
| `complaints.settings` | The 311 settings, and who gets 311 alerts |

Administrative Staff have all four. A migration gives `complaints.work_orders` to
whoever was given `complaints.manage` by hand; the other two must be granted.

## Positions

A position is a suggested user type plus extra permissions. The list is in
`api/app/accounts/positions.py` and served by `GET /api/users/positions`.

| Position | User type | Extra permissions |
|---|---|---|
| City Clerk or Deputy Clerk | Administrative Staff | none |
| Department Head | Non-Administrative Staff | propose items |
| Treasurer or Finance | Non-Administrative Staff | utilities, citations, view records, propose items |
| Utility Billing Clerk | Non-Administrative Staff | utilities |
| Building Inspector | Non-Administrative Staff | permits, complaints, licensing |
| Code Enforcement Officer | Non-Administrative Staff | complaints, work orders, who complained, citations |
| Public Works | Non-Administrative Staff | work orders and assets |
| Communications | Non-Administrative Staff | notices, pages, blog, photos, calendar |
| Mayor or Council Member | Council Member | none |
| Other Employee or Contractor | Non-Administrative Staff | none |

Rules:

- Choosing a position fills in the user type and the checkboxes. The account
  stores only those, so changing this list later changes nobody's access.
- Permissions of modules that are off are left out of a position.
- Specialists start from Non-Administrative Staff, because permissions can only
  be added to a type. Read-Only is not used: the app treats it like the public.
- The position is not written to Department / Title, which permit review routing
  matches on.

## The screen

Add User asks for **Position** first, lists what the person will be able to do,
and keeps user type and checkboxes under **Customize**. Changing either turns the
position into Custom. Edit Grants offers the same list and says when it will
change the user type.

## Not done

- Positions a city can define or rename.
- Keeping accounts linked to a position.
- Taking a permission away from a user type.
