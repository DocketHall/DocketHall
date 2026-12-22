# DocketHall UI review

Reviewed 2026-12-21, commit `6a6a557`.

## Status: implemented 2026-12-21

The findings below describe the app **before** the work. All high, medium and low findings were addressed, except for what is listed under "Still open".

- **Names (M5):** the recommended names were approved and are in use.
- **`/portal` (H8):** deleted, with no redirect, because nothing is live yet. `/permits` now has the required documents and status lookup.
- **`/app/billing` (M6, H9):** removed. License and miscellaneous bills are at **License & Other Fees** (`/app/license-fees`), open to anyone with `licensing.manage`, and payment alerts link to the ledger for that bill's type.
- **Shared pieces now in use:** `PageHeader`, `DataTable`, `CreatePanel`, `ModalHeader`, `StatusBadge`, `EmptyState`, `LoadingSkeleton`, `ActionMenu`, `AccountMenu`, `unsavedChanges.js`, and the date and money helpers in `core/api.js`.

**Still open**

- About 4,100 inline styles remain, and there is no lint rule against new ones.
- Row actions (M12): Users and Calendar use the menu, and list deletes say "Delete". Other lists still show several buttons per row.
- Creating (M10): the forms that sat above lists now open from a button. Notices, Forms, Users and Contractors still use a "+ Create" tab.
- On phones, Permit Preferences and the public calendar still scroll sideways inside their own card.
- The items under "Not covered" below are still unchecked.

## Summary

The foundation is good: one stylesheet, one modal component, accessible tabs, confirmations on the deletes I tried, no page-level sideways scrolling at 390px, and very few automated accessibility failures. The app does not feel fully consistent because **shared components exist but pages often don't use them**, and because the staff workspace kept its older header when the public site got a new one.

Fix these first:

1. On a phone, the staff **Menu** button appears to do nothing once you have scrolled (H1).
2. The workspace header permanently covers about a quarter of a phone screen (H2).
3. Leaving a page silently discards whatever was typed (H3).
4. On Manage Users, the action buttons are cut off at a 1440px window (H4).
5. The permit application starts with a permit type already chosen and marked done (H5).

## How this was checked

- Ran this checkout in an isolated Docker stack with the Millbrook demo data.
- Opened 78 role/page combinations plus two bad addresses (public, resident, admin) at 1440px and 390px wide, with an axe accessibility scan at 1440px.
- Opened detail pages, dialogs, menus and an empty form submission; spot-checked the council and inspector landing pages.
- Traced findings to source. Items marked **(code)** were found by reading, not by seeing them on screen.

**Not covered:** Stripe checkout, email, live meetings, offline inspection, custom color themes, hero image layout, Safari/Firefox, real devices, and screen readers. No application code was changed during the review itself.

Paths are relative to `web/src/` unless noted.

---

## High: blocks or misleads people

### H1. Mobile menu opens off-screen
After scrolling, tapping **Menu** changes the button to "Close" but nothing visible appears. The header is sticky, while the menu opens in the normal page flow above the current scroll position. Measured: the menu's bottom edge was 329px above the top of the screen.
- **Where:** `core/CoreShell.jsx` (`nav#menu`), `web/app.css` `nav.mobile-open`
- **Fix:** Make it a fixed drawer under the header with its own scrolling, and move focus into it on open.

### H2. Workspace header takes 207px of an 844px phone screen
It wraps to four rows and stays there while scrolling: brand, Menu, name, notifications, launcher, Help, My Account, Change Password, Sign out. The public header is also tall, at about 161px.
- **Where:** `core/CoreShell.jsx:618` onward
- **Fix:** Use the existing `AccountMenu`. It already has `inWorkspace` and `onChangePassword` props for this, but nothing passes them. On phones keep only logo, Menu, notifications and account.

### H3. Unsaved work is lost without warning
I typed into New Page, New Blog Post, Permit Application and Complaint Preferences, clicked another menu item, then went back. All four lost the text with no prompt. There is no `beforeunload` handler anywhere, so refresh and tab close are unprotected too. The permit form has a manual **Save Draft**, but nothing reminds people to use it.
- **Where:** `navigate()` in `core/CoreShell.jsx`
- **Fix:** Add one shared "unsaved changes" hook that guards both in-app navigation and browser unload.

### H4. Manage Users hides its own action buttons
At 1440px the table is 117px wider than its card. **Last Login** is cut off and **Actions** is out of view. The squeezed action buttons stack vertically, making most rows 190px tall with nothing visible to explain the gap.
- **Where:** `core/UsersPage.jsx:380-600`
- **Fix:** Move row actions into the existing `ActionMenu` and combine lesser columns.

### H5. Permit application preselects a permit
The form opens on the first permit type and use (Conditional Use Permit, Home Occupation, $125 in the demo) and shows step 1 as done. A resident can apply for the wrong permit without ever choosing one.
- **Where:** `modules/permits/PermitApplyPage.jsx:88-93`, `:342`
- **Fix:** Start on "Choose a permit type" unless the link supplied one, and leave step 1 active.

### H6. "Ask City Hall" covers page controls
The floating button sits over table actions. On Public FAQs it overlapped both Edit and Delete for a row. The same overlap shows on Agendas, Work Orders, Contractors, PDF Accessibility and Manage Modules.
- **Where:** `core/AiAssistantBar.jsx:320`
- **Fix:** Move the staff assistant into the header.

### H7. "Pay a Bill" never appears on the home page
The hero button looks for a tab with id `pay`, but the tabs are `utilities` and `citations`, so it is always filtered out. The `/pay` page itself works.
- **Where:** `home.jsx:733`
- **Fix:** Show it when either billing module is enabled.

### H8. Two public permit pages, each missing something

| | `/permits` | `/portal` |
|---|---|---|
| Layout | Cards | Table |
| Fees | Yes, shown twice per card | **No** |
| Required documents | **No** | Yes |
| Permit status lookup | **No** | Yes |
| Link back to all services | Yes | **No** |

The cards read `required_documents`, while the portal reads `requires_coi`, `requires_plans` and `requires_survey`, which is why documents never show on the cards.
- **Where:** `public/CivicRecordsPublicTabs.jsx:133-178`, `portal.jsx`
- **Decision (2026-12-21): keep `/permits`, retire `/portal`.**
- **Before removing `/portal`:** add required documents and the status lookup to `/permits`, and show the fee once.
- **Then:** delete `/portal` (no redirect needed; nothing is live yet). Update the links in the footer, code reader, permit form, Permit Preferences, search results, seeded quick links (`api/app/pages.py`), help guide, permit emails (`api/app/permits/`) and docs.

### H9. "Payment Not Credited" alerts link to a page that doesn't exist **(code)**
The urgent alert and its email link to `billing-manage`, which is not a workspace route, so staff land back on Action Items. The same dead link is returned by two assistant payment actions.
- **Where:** `api/app/notifications.py:656`, `api/app/payments/stripe_routes.py:512`, `api/app/ai_tools_ext/exec_admin.py:292`, `:364`
- **Fix:** Point them at the ledger for that bill's type, as part of M6.

---

## Medium: inconsistent or confusing

### Navigation

**M1. Workspace and public headers differ.** Public pages have search and an avatar menu. The workspace has loose buttons and no search. "Sign Out" and "Sign out" both appear. *Fix with H2.*

**M2. The sidebar loses your place in Simple mode.** Six pages highlight nothing: Citation CSV Import, GL Reconciliation, Assets, Boards & Commissions, Late Fees & Tax Roll, and Utility Rates. The check that keeps the current page visible compares only the first part of the address. `CoreShell.jsx`, `modeItems` filter. *Fix: compare the full route.*

**M3. Some pages have no browser title or highlight.** Finalized Agendas and Propose Agenda Item, opened from the Staff view, are titled only "City of Millbrook - DocketHall". Title lookup searches only the current view's menu. `CoreShell.jsx`, `activeNavMeta`.

**M4. Menu names don't match page names.**

| Menu | Page heading |
|---|---|
| Submission Backlog | Manage Agendas |
| Reservations & Events | Calendar & Facility Reservations |
| 311 & Code Preferences | Complaint Preferences |
| Permit Preferences | Permit Catalog & Portal Settings |
| Late Fees & Tax Roll | Delinquency & Tax Certification |
| Public FAQs; Boards & Commissions | Directory, Local Resources & FAQs |
| FOIA / Public Records | Contracts, Resolutions & Document Repository |
| Work Orders & Assets | 311 / Work Orders (assets are a separate page) |

*Fix: use the menu label as the heading.*

**M5. One feature, many names.** The complaints area is called Complaints, Report an Issue, Report 311, Report 311 / Complaint, Complaints & 311, 311 Service Request, and File an Administrative Complaint. The assistant is called Ask City Hall, AI Admin Assistant, City Assistant and AI Assistant. 

*Names (approved 2026-12-21):*

| Where | Name |
|---|---|
| Public card, page, footer, launcher | **Report an Issue** |
| Choice 1 on that page | **Request a City Service (311)**: potholes, streetlights, parks |
| Choice 2 on that page | **File a Code Complaint**: property and ordinance violations |
| Resident's own list | **My Reports** |
| Staff menu | **311 & Code Enforcement** |
| Public log | **Complaint Log Book** (unchanged; it is the formal record) |
| Public assistant | **Ask City Hall** |
| Staff assistant | **Staff Assistant** |

"Report an Issue" fits both a pothole and a neighbor dispute; "complaint" fits only the second. The two assistants need separate names because the staff one changes records, while the public one only answers questions.

**M6. `/app/billing` has no menu entry.** It combines the utility and citation ledgers, which already have their own pages.

**Decision (2026-12-21): retire it.** One thing must move first: it is the only staff ledger that lists **license** bills (created by Generate Renewal Bills) and **miscellaneous fees**. Without a replacement, staff could not view those bills or record payments on them.
- Add a "License & Other Fees" ledger under Licensing & Compliance, then remove the `/app/billing` route.
- Keep `BillingManagePage.jsx`; the utility and citation pages are built on it.
- Update the two browser tests that open `/app/billing` (`e2e/specs/09`, `10`).

**M7. Bad addresses are handled poorly.** Unknown public URLs show nginx's bare "404 Not Found" page (`web/nginx.conf:263`). Unknown or forbidden workspace URLs silently redirect to Action Items or My Account. *Fix: add a branded 404 and a "not found or no access" message.*

**M8. Back links vary.** "Back to List", "All Agendas", "Back to Queue", "All Code Chapters", "Back to All Posts". The shared `Breadcrumb` component is used nowhere. *Fix: use it on every detail page.*

### Page layout

**M9. Getting Started cards push content down.** They sit above the page heading on most staff pages, moving it from about 125px to about 270px down on desktop, and to roughly 500-680px on phones. Agendas places its card below the heading instead. They also remain on permit detail pages, and a primary **Setup Wizard** button appears even on My Account. *Fix: collapse to one line below the heading, and show the wizard only until setup is finished.*

**M10. Creating something works three ways.** A form above the list (Blog, Pages, Directory, Gallery, Assets), a "+ Create" tab (Notices, Forms, Users, Contractors), or a header button (Permits). *Fix: use a header button that opens the form, so the list always comes first.*

**M11. Headings and widths drift.** The heading is inside a card on Action Items, My Account and Utility Accounts, and outside elsewhere. Field Inspector is narrow and centered; Utility Rates and File a Complaint are narrow and left-aligned. *Fix: add one shared `PageHeader` and two standard widths.*

**M12. Row actions vary.** Main actions appear as Manage, Open, Edit, Responses, a linked title, or nothing but a linked ID. Removal is "Delete" on some lists and "Remove" on others. Bills show five buttons per row. *Fix: linked title, at most one visible action, the rest in `ActionMenu`. Reserve "Remove" for unlinking.*

**M13. Side panels squeeze their tables.** Opening a complaint or record cuts the list's right-hand columns off, including Status. In the record panel the Close button wraps to "Clos / e". *Fix: show fewer list columns while the panel is open.*

### Status, color and dates

**M14. Amber badges don't mean anything.** `badge draft` (the warning color) is used for blog categories, form types, contractor types, tags and counts. The clearest error: published City Code chapters show **Published** in amber because the class is hard-coded (`modules/codification/CodificationAdminPage.jsx:547`), while sections use green. *Fix: use `badge neutral` for categories and counts.*

**M15. The same status looks different by page.**
- A submitted permit is amber and lowercase for staff, but would be blue "Submitted" in the public lookup **(code)**. A submitted complaint is blue.
- "Unpaid" is a red badge in the ledger and plain text under Meter Reader.
- Record status is plain lowercase "active"; reservations show lowercase "approved".

There are three separate `StatusBadge` implementations plus several local helpers, and the shared one is used only by the portal. *Fix: use `core/StatusBadge.jsx` everywhere.*

**M16. Date formats are mixed.** `2027-01-04`, `1/10/2027`, and `12/21/2026, 6:36:34 PM` all appear, and public blog posts show seconds. *Fix: one format such as "Jan 4, 2027", adding time without seconds only where useful.*

### Forms and dialogs

**M17. Sign-out errors are unstyled (code).** Home, portal, code reader and the re-authentication dialog use `className="msg error"`, but `app.css` has no `.msg` rule. *Fix: use `error-msg`.*

**M18. Confirmation wording is vague.** Deletes are titled "Confirm destructive action" with a button reading "Delete / Confirm", and don't say whether it can be undone. *Fix: "Delete permit PRM-2026-0003?", the consequence, then "Delete permit". Default is in `core/ConfirmDialog.jsx:172-176`.*

**M19. Dialogs come in two styles.** Some use the shared modal classes (16px corners, ✕ button). Others are styled inline (12px corners, no ✕, different layer order). Change Password shows both ✕ and "Close". *Fix: give `ModalDialog` a standard header and footer.*

**M20. Required fields are inconsistent.** Sign In says "Fields marked with * are required" but marks none. *Fix: mark them or drop the note. The link there also says "Register" where the header says "Create Account".*

**M21. Placeholder text is wrong or misleading.**
- Complaint lookup suggests `COM-2026-0001`; real numbers start with `CMP-` (`public/ComplaintsPublicTab.jsx:497`).
- Issue Citation shows water and sewer examples (`core/BillingManagePage.jsx:573`, `:595`).
- Utility settings use "CITY OF OAKDALE", which looks like saved data.
- Help text points to "Admin → Integrations"; the menu says Site & Access → Email & Integrations (`core/ModuleNotificationsCard.jsx:124`).

### Phones

**M22. Most tables don't adapt.** Only 5 of 90 use the existing `responsive-cards` style. On Permit Review, status and actions are off to the right with no hint to scroll. *Fix: apply it to the main work queues first.*

**M23. Form fields get too narrow.** On the permit application, Email, Phone, Building Name and Suite share rows at about 75px each, too small to read an email address. `app.css` forces `min-width: 0` on `.row` children. *Fix: stack fields below about 480px.*

---

## Low: polish

- **L1.** An empty white card appears at the bottom of `/blog` when there is only one page of posts (`modules/blog/BlogPublicTab.jsx`, pagination card).
- **L2.** The Help guide shows raw backticks: ``Public Portal (`/`)``.
- **L3.** The billing page subtitle shows the developer path `/#pay` to staff (`core/BillingManagePage.jsx:397`).
- **L4.** Filter buttons have three looks: pill with check mark (home), pill (Permit Review), square (Action Items, Blog, Directory). Permit Review also offers the same status filter twice, as a dropdown and as chips.
- **L5.** `/portal` "Apply Online" buttons wrap onto two lines on desktop.
- **L6.** Loading is mostly plain "Loading…" text, although `LoadingSkeleton` exists. Empty lists are mostly plain sentences, and `EmptyState` is used nowhere.
- **L7.** axe found skipped heading levels on 12 pages (including `/records`, `/notices`, `/blog`, `/forms`, `/calendar`, FOIA, Work Orders and General & Branding) and undersized checkboxes in Gallery. Apart from the bare 404 page, it reported nothing else.
- **L8.** Audit Log categories show internal names such as `municipal_bills`.
- **L9.** My Account's seven summary tiles leave one alone on a second row.

## Root cause

| Shared piece | Current use |
|---|---|
| `Breadcrumb`, `EmptyState` | Never used |
| `AccountMenu` | Public pages only |
| `StatusBadge` (core) | Portal only |
| `LoadingSkeleton` | Workspace shell only |
| `ActionMenu` | One place |
| Inline `style={{…}}` | About 4,200, in 128 files |
| Distinct inline font sizes | 48 |

Fixing pages one at a time will not hold unless the shared pieces become the default. A lint rule against new inline font sizes and colors would help.

## Suggested order

1. **Quick fixes:** H5, H7, M2, M3, M14 (Published badge), M17, M20, M21, L1-L3.
2. **Workspace header and mobile menu, together:** H1, H2, H6, M1.
3. **Protect typed work:** H3.
4. **Shared page pieces** (`PageHeader`, `StatusBadge`, dates, row actions, dialogs), applied to Permits first and then module by module: H4, M8-M19, M22, M23.
5. **Decisions:** `/permits` stays and `/portal` goes (H8, decided); `/app/billing` goes once license and other fees have a new home (M6, H9, decided); names are approved (M5).

`docs/CIVIC_STOREFRONT_UI_AND_WCAG_CHECKLIST.md` was out of date and is now marked archived.
