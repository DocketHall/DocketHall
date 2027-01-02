# Full Application Accessibility & WCAG 2.1 AA Checklist

This checklist covers **every page, route, tab, modal, drawer, and React-constructed sub-view** in DocketHall, plus a **complete app-aware WCAG 2.1 (Level A & AA) evaluation** for items that require manual browser, keyboard, zoom, or screen-reader verification beyond `axe-core`, Vitest, and static checks.

> **Tip:** Deploy your branch locally first with `bash scripts/deploy.sh` and test against the live stack (typically `http://localhost:8080`).

---

## Pre-Test Setup & Keyboard-Only Ground Rules

- [ ] **Browser & Assistive Tech Matrix:** Test in at least one desktop browser (Chrome/Safari/Firefox) with **keyboard only (no mouse/trackpad)**, and spot-check critical flows with **VoiceOver (macOS)** or **NVDA (Windows)** + mobile touch emulation.
- [ ] **Global Keyboard Expectations on Every View:**
  - [ ] `Tab` / `Shift+Tab` moves focus in logical visual reading order with a clearly visible focus ring on every interactive element (nothing skipped, nothing trapped).
  - [x] **Skip Link:** Pressing `Tab` on page load reveals "Skip to main content" and `Enter` moves focus to `<main>`.
  - [x] **Tablists (`role="tablist"`):** `ArrowLeft` / `ArrowRight` (and `Home` / `End`) moves between tabs; `Tab` moves from the active tab into the tab panel content.
  - [x] **Modals & Drawers (`ModalDialog`, `ConfirmDialog`, `AuthModal`, `SetupWizardModal`, AI drawers):** Focus moves inside on open, `Tab` stays trapped inside (or stays within the dialog), `Escape` closes it, and **focus returns to the exact button/link that opened it**.
  - [x] **Scrollable Tables:** Horizontal-scroll table wrappers (`role="region" tabIndex={0}`) can be focused and scrolled with `ArrowLeft` / `ArrowRight`.
  - [ ] **No Accidental Double-Focus / Hidden Focus:** Closed menus, collapsed accordions, and off-screen mobile nav drawers do not receive `Tab` focus.

---

## Part 1: Public Portal Workflows (`/`, `/codification`)

### 1.1 Public Home & Overview (`/`)
- [x] **Header & Banner:** Urgent Alert Banner (if active), Demo Banner (if demo mode), city logo/title, and Sign In / Register (or signed-in user menu + `ActionGavel` + "My Account" / "Go to Staff Portal") are all keyboard-reachable.
- [x] **Overview Hero & Global Search (`GlobalSearchBar`):**
  - [x] Type < 2 characters and submit → verify Search button stays enabled and live status hint is announced.
  - [x] Type a valid query → navigate search results via keyboard and open a result.
- [x] **City Services Grid:**
  - [x] Tab through service cards; activate **"Show All City Services (N)" / "Show Fewer Services"** toggle and verify newly revealed cards are reachable.
- [ ] **Overview Widgets:**
  - [x] Recent Blog Posts widget (open a post → transitions to React-constructed post detail view).
  - [ ] Upcoming Events widget (open event / view calendar).
  - [x] Transparency Snapshot Bar (links into `/transparency`).
- [x] **Edit Home Text Modal (when logged in as staff):** Open edit modal, edit text, save or press `Escape`, verify focus returns to trigger.

### 1.2 Auth & Account Modals (`AuthModal` on `/`)
- [ ] **Sign In View:** Tab through username/email, password, "Forgot password?", Submit, and Close (`Escape` restores focus). Submit empty/invalid credentials and verify error alert is announced.
- [ ] **Register View:** Switch to Register tab/mode; tab through all registration fields and submit.
- [ ] **Forgot Password & Reset Token View (`/#reset=<token>`):** Verify form fields, validation errors, and keyboard submission.

### 1.3 Floating & Embedded Ask City Hall (`PublicAiAssistant`)
- [ ] **Floating Drawer ("Ask City Hall"):** Open with keyboard, verify `role="dialog"` / focus moves into drawer, submit a question, verify streaming/markdown response and table scroll regions, press `Escape` to close and restore focus. *(Unchecked 2026-12-21: review found failures; code fixed, needs re-verification.)*
- [x] **Embedded Tab (`/assistant`):** Navigate to Ask City Hall and verify all controls work without a modal trap.

### 1.4 Public Tabs & React-Constructed Nested Views (on `/`)
Each of these is rendered dynamically in React via tab selection or direct URL (`/agendas`, `/permits`, etc.):
- [x] **Agendas (`/agendas` — `AgendasPublicTab`):**
  - [x] Filter/search agendas table.
  - [x] Select an agenda → **React-constructed Agenda Detail view** (verify heading receives focus, Back button returns focus to list).
  - [x] **Speaker Signup (`SpeakerSignupSection`):** Expand/fill speaker signup form and submit.
  - [x] **Live Voting Board (`LiveVotingBoardModal`):** Open modal, read live votes, close with `Escape`.
- [x] **Permits (`/permits` — `PermitsPublicTab`):** Browse permit types, trigger Apply (redirects to `/app/permits-apply` or opens `AuthModal` with `next` URL).
- [x] **City Code (`/codification` — `CodePublicTab` / `CodeLibraryViewer`):**
  - [x] Navigate Table of Contents tree with keyboard, search sections, open a section in the reader, test print/history actions.
- [x] **Public Records & FOIA (`/records` — `RecordsPublicTab`):** Search public records table; open/submit FOIA request form.
- [x] **Report an Issue (`/complaints` — `ComplaintsPublicTab`):**
  - [x] Switch between **Log Book** (searchable table), **File a Code Complaint** form, and **Track / 311** lookup.
- [ ] **Calendar & Programs (`/calendar` — `CalendarPublicTab` & `ProgramsPublicSection`):**
  - [ ] Switch between **Calendar Events**, **Reserve Facility** form, and **Programs** (select a program → React-constructed registration form heading receives focus).
- [x] **Notices (`/notices` — `NoticesPublicTab`):** Browse notices list → click a notice to open **React-constructed Notice Detail view** and navigate back.
- [ ] **Blog / News (`/blog` — `BlogPublicTab`):** Filter by category, search posts → open a post (**React-constructed Post Detail view**) → submit a comment (if enabled). *(Unchecked 2026-12-21: review found failures; code fixed, needs re-verification.)*
- [ ] **Gallery (`/gallery` — `GalleryPublicTab`):** Browse albums → open an album (**React-constructed Album Detail view**) → open a photo (**React-constructed Photo Lightbox modal**), test Next/Prev/Close (`Escape`). *(Unchecked 2026-12-21: review found failures; code fixed, needs re-verification.)*
- [x] **Directory (`/directory` — `DirectoryPublicTab`):** Switch sub-views (Contacts, Resources, Boards & Commissions, Locations, FAQs) and search/expand items.
- [x] **Forms (`/forms` — `FormsPublicTab`):** Browse forms list → select a form (**React-constructed Active Form view**, verify `#pub-active-form-title` receives focus) → fill custom fields and submit.
- [x] **Pages (`/pages` — `PagesPublicTab`):** Browse custom CMS pages → open a page (**React-constructed Page Reader view**).
- [x] **Pay Bills (`/pay`, `/utilities`, `/citations` — `PayBillsPublicTab`):** Look up a bill/utility/citation by number/address, inspect results table, trigger payment action.
- [x] **Transparency (`/transparency` — `TransparencyPublicTab`):** Verify all 3 data tables (311 & Code Response Time, Permit Turnaround Times, FOIA Fulfillment Compliance) have keyboard-scrollable regions and readable headers.
- [x] **Pick-a-Spot Reservations (`/reserve`):** Browse available maps/spots, review multi-map descriptions on labeled lines, and submit a reservation request with keyboard. *(Automated browser/AI checks passed 2026-12-30; interactive VoiceOver reservation flow tracked in [#882](https://github.com/DocketHall/DocketHall/issues/882).)*
- [x] **Accessibility Statement (`/pages/accessibility-statement`):** Review live published test results and open **Request an accessible version** dialog (verified with VoiceOver on macOS 26.6.2).
- [x] **Public Help (`/help`):** Navigate help guides and link directly to individual guides.

### 1.5 Direct Public SPA Entry Points
- [x] **Permits Portal (`/permits`):**
  - [x] Skip link → Search Permit Type or Use, Filter By Permit Type, Rows Per Page, Pagination (`Prev`/`Next`), Apply Online links.
  - [x] **Check Permit Status (`PermitLookupCard`):** Enter Permit # or address, submit, verify results table.
- [x] **City Code (`/codification`, aliased from `/code`, served via `index.html`):**
  - [x] Skip link → Header links (`Permits Portal`, `Sign In`) → `CodeLibraryViewer` TOC, search, and section reader. *(Toolbar title bound to chapter/section counts via `role="group"` + `aria-labelledby`, fixed 2026-12-29.)*

---

## Part 2: Authenticated Resident / Member / Applicant Workflows (`/app`)

> Test logged in as an `applicant` / resident user (and also test switching to **Resident View** from a staff account via the sidebar view toggle).

- [x] **My Account (`/app/my-account` — `MyAccountPage`):**
  - [x] Arrow-key navigate all tabs, including surfaced Reservations, Spot Rentals, Utility Bills, Citations, Permits, Contractor Profile, Complaints, Records, and Forms. *(Automated browser/AI checks passed 2026-12-30; seeded-row coverage tracked in [#882](https://github.com/DocketHall/DocketHall/issues/882).)*
  - [ ] Add, edit and delete an address under My addresses (`/app/resident-addresses` for staff verification); focus must return to the button used, or to the heading.
  - [ ] Update profile details, test `ContractorProfileCard` (if contractor), open any linked item.
- [x] **Apply for a Permit (`/app/permits-apply` — `PermitApplyPage`):**
  - [x] Select Permit Type & Use, use `ParcelAutocompleteInput` (verify keyboard arrow selection and full-width input with no clipped placeholder), fill `CustomFieldsRenderer` fields (including repeatable tables/checkboxes/dates), upload documents, submit.
- [x] **My Permits (`/app/my-permits` & `/app/my-permits/<id>` — `MyPermitsPage` + `PermitDetailWorkspace`):**
  - [x] Select a permit from list → opens **React-constructed Permit Detail Workspace**.
  - [x] Navigate all 5 workspace tabs: **Workflow**, **Inspections**, **Fees** (pay/receipt), **Documents** (upload/download), **Planning**.
- [x] **File a Code Complaint (`/app/complaints-file` — `ComplaintsFilePage`):** Fill category, location, description, attachments, and submit.
- [x] **My Reports (`/app/my-complaints` — `MyComplaintsPage`):** View submitted complaints and inspect status/details.
- [x] **Action Items (`/app/action-items` — `ActionItemsPage`):** Review assigned items, filter, navigate to linked agenda/permit/complaint.
- [x] **Help & Docs (`/app/help` or `/app/docs` — `HelpDocsPage`):** Navigate help sections, search/expand topics.
- [x] **Header Controls (`CoreShell`):**
  - [x] `ActionGavel` button/popover in header.
  - [x] **Change Password Modal (`pwOpen`):** Open from user menu, tab through fields, submit or press `Escape`.

---

## Part 3: Authenticated Staff & Module Management Workflows (`/app`)

> Ensure you test **Simple Mode** vs **Full Mode** toggle in the sidebar so `ADVANCED_SECTIONS` routes are visible and tested.

### 3.1 Agendas & Council
- [x] **Agendas List (`/app/agendas` — `AgendasListPage`):**
  - [x] Arrow-key navigate tabs: `Agendas`, `Queue` (`/app/backlog`), `Create`.
  - [x] Open **`ImportAgendaDialog`** and **`AgendaQuickGuideModal`**; test `Escape` and focus return.
- [x] **Agenda Detail (`/app/agendas/<id>` — `AgendaDetailPage`):**
  - [x] **Edit / Details tab:** Edit meeting metadata, `InlineEditable` fields (Enter/Space to edit, Escape to cancel).
  - [x] **Contents tab (`/contents` — `AgendaContentsTab` & `AgendaItemsTab`):** Add/edit/reorder agenda items (`AgendaItemForms`), attach documents, verify **Print Full Packet PDF** (`packet-print.pdf`), and verify **Summary PDF** is hidden when a meeting uses an uploaded packet. *(Meeting title in `AgendaContentsTab` marked up as `<h2>`, fixed 2026-12-29.)*
  - [x] **Live Meeting tab (`/live` — `LiveMeetingTab` & `SpeakerQueuePanel`):** Start/manage live meeting, call roll/votes, manage speaker queue.
  - [x] **Minutes tab (`/minutes` — `AgendaMinutesTab`):** Edit/approve minutes with `RichTextEditor`, finalize/publish.
- [x] **Finalized Agendas (`/app/finalized-agendas` — `FinalizedAgendasPage`):** Filter, view packet/PDF, export.
- [x] **Council Members (`/app/council` — `CouncilPage`):** Add/edit/reorder council members and roles.
- [x] **Agenda Preferences (`/app/preferences-agenda` — `AgendaPrefsPage`):**
  - [x] Arrow-key navigate tabs: `Cover`, `Structure`, `Templates`, `Notifications`.

### 3.2 Permits, Inspections & Licensing
- [x] **Permits Review (`/app/permits-review` & `/app/permits-review/<id>` — `PermitsReviewPage` + `PermitDetailWorkspace`):**
  - [x] Filter/search permits queue; open a permit into `PermitDetailWorkspace`.
  - [x] Test all 5 tabs: **Workflow** (status transitions, **Linked Permits** Relationship select + add/remove), **Inspections** (schedule/record result), **Fees** (add fee, record payment), **Documents**, **Planning**.
- [x] **Field Inspector (`/app/field-inspector` — `FieldInspectorPage`):**
  - [x] Arrow-key navigate tabs: `Today`, `Mine`, `Scheduled`, `Map`, `Completed`; complete an inspection checklist.
- [x] **Property Profile (`/app/properties` — `PropertyProfilePage`):** Search parcel/address (`ParcelAutocompleteInput`), inspect linked permits/complaints/notes.
- [x] **Permits Reports (`/app/permits-reports` — `PermitsReportsPage`):** Filter date ranges, inspect summary tables, export CSV.
- [x] **Permits Preferences & Catalog (`/app/preferences-permits` — `PermitCatalogAdminPage`):**
  - [x] Arrow-key navigate tabs: `Catalog` (types, uses, custom fields builder), `Portal`, `Notifications`.
- [x] **Licensing Module:**
  - [x] **Contractors (`/app/contractors` — `ContractorsManagePage`):** Tabs `Directory`, `Add` + edit contractor modal.
  - [x] **Compliance Programs (`/app/compliance-programs` — `ComplianceProgramsPage`):** Tabs `Directory`, `Add` + enrollments.
  - [x] **Renewals (`/app/renewals` — `RenewalsPage`):** Filter upcoming/overdue renewals and trigger notices.

### 3.3 311 & Code Enforcement
- [x] **Complaints Manage (`/app/complaints-manage` & `/app/complaints-manage/<id>` — `ComplaintsManagePage`):**
  - [x] Arrow-key navigate tabs: `Queue`, `Reinspection`, `Work Orders`, `Assets` (`AssetsManageTab`), `Intake`.
  - [x] Open a complaint detail view (`/app/complaints-manage/<id>`), assign staff, add notes/photos, update status.
- [x] **Complaint Log (`/app/complaints-log` & `/app/complaints-log/<id>` — `ComplaintLogPage`):** Search log and open detail view.
- [x] **Complaint Preferences (`/app/preferences-complaints` — `ComplaintPrefsPage`):** Categories, SLA defaults, notifications.

### 3.4 Codification
- [x] **Codification Admin (`/app/codification-admin` — `CodificationAdminPage`):**
  - [x] Arrow-key navigate tabs: `Tree` (`SectionEditor` + `/app/codification-admin/sections/<id>`) and `Import` (`CodificationImportStudio`).
  - [x] Create/edit/reorder code chapters & sections, save changes.

### 3.5 Records & FOIA
- [x] **Records Repository (`/app/records-repo` & `/app/records-repo/<id>` — `RecordsPage` + `FoiaRequestsTab`):**
  - [x] Arrow-key navigate tabs: `Repository`, `FOIA`, `Add`, `Notifications`.
  - [x] Open a record detail view; process a FOIA request (status, redaction/response, fulfillment).

### 3.6 Calendar & Programs
- [x] **Calendar Manage (`/app/calendar-manage` — `CalendarManagePage` + `ProgramsManageTab`):**
  - [x] Arrow-key navigate tabs: `Reservations`, `Events`, `Programs`.
  - [x] Approve/deny reservation, create/edit event, create/manage program & roster.
- [x] **Calendar Preferences (`/app/preferences-calendar` — `CalendarPrefsPage`):** Facilities, hours, booking rules.
- [x] **Pick-a-Spot Manage (`/app/spots` — `SpotsManagePage`):** Configure maps, spots, pricing, and orders. *(Automated browser/AI checks passed 2026-12-30; interactive VoiceOver flow tracked in [#882](https://github.com/DocketHall/DocketHall/issues/882).)*

### 3.7 Communications & CMS
- [x] **Blog Manage (`/app/blog-manage` & `/app/blog-admin` — `BlogManagePage` + `BlogSecondaryTabs`):**
  - [x] Arrow-key navigate tabs: `Posts`, `Categories`, `Comments`, `Settings`.
  - [x] Edit a post (`/posts/<id>`) with `RichTextEditor`, edit a category (`/categories/<id>`), moderate comments.
- [x] **Notices Manage (`/app/notices-manage` & `/app/notices-manage/<id>` — `NoticesManagePage`):**
  - [x] Arrow-key navigate tabs: `List`, `Create`, `Notifications`; open/edit a notice.
- [x] **Directory Manage (`/app/directory-manage` — `DirectoryManagePage`):**
  - [x] Arrow-key navigate tabs: `Contacts`, `Resources`, `Boards`, `Locations`, `FAQs`; add/edit entries.
- [x] **Pages Manage (`/app/pages-manage` — `PagesManagePage`):**
  - [x] Arrow-key navigate tabs: `Pages`, `Links`; create/edit a CMS page with `RichTextEditor` and manage nav links.
- [x] **Forms Manage (`/app/forms-manage` — `FormsManagePage`):**
  - [x] Arrow-key navigate tabs: `List`, `Create`, `Notifications`.
  - [x] Open a form (`/app/forms-manage/<id>`) and its **Submissions view** (`/app/forms-manage/<id>/submissions`).
- [x] **Gallery Manage (`/app/gallery-manage` — `GalleryManagePage`):** Create album, upload photos, edit alt text/captions, reorder.
- [ ] **Spending Approvals (`/app/spending` & `/app/spending/<id>` — `SpendingPage`):** Filter and search the list, add an approval, open it, add an invoice past the limit (a question that needs a reason), record a change of the limit.

### 3.8 Utilities, Citations & Billing
- [x] **Utility Billing (`/app/utilities-manage` — `UtilityBillingWorkspace`):**
  - [x] Arrow-key navigate tabs: `Accounts` (`UtilityAccountsTab`), `Batch`, `Delinquency` (`UtilityDelinquencyTab`), `Rates`, `Ledger`.
- [x] **Billing & Citations (`/app/license-fees` & `/app/citations-manage` — `BillingManagePage` + `CitationsContestsTab`):**
  - [x] Arrow-key navigate tabs: `Ledger`, `Create`, `Tools`, `Reconciliation` (and `Contests` on citations).
- [x] **Automatic Late Fees (`/app/automatic-late-fees` — `LateFeesPage`):** Configure flat vs. percent fee rules, review warning confirmation dialog, and save (verified in automated browser checks and VoiceOver).
- [x] **Resident Addresses (`/app/resident-addresses` — `ResidentAddressesPage`):** Review and verify resident addresses with keyboard.

---

## Part 4: Admin, System Preferences & Shell Workflows (`/app`)

- [x] **Users (`/app/users` — `UsersPage`):**
  - [x] Arrow-key navigate tabs: `Directory`, `Add`.
  - [x] Open edit user / permissions modal, toggle role/permissions, save or `Escape`.
- [x] **Modules (`/app/modules` — `ModulesPage`):** Toggle modules and sub-features in the table.
- [x] **General Preferences (`/app/preferences-general` — `GeneralPrefsPage`):**
  - [x] Arrow-key navigate tabs: `Identity`, `Homepage`, `Theme`, `Updates`.
  - [x] Test theme preset/color pickers, homepage card visibility toggles, and system update log (`<pre tabIndex={0}>`).
- [x] **Integrations (`/app/integrations` — `IntegrationsPage` + `IntegrationsCards` + `WebhooksTab`):**
  - [x] Arrow-key navigate all 8 tabs: `Email`, `Subscribers`, `Payments`, `Print & Mail`, `Webhooks`, `Google`, `Gemini`, `O365`.
- [x] **SLA & Escalation (`/app/sla-rules` — `SlaEscalationPage`):**
  - [x] Arrow-key navigate tabs: `Alerts`, `Rules`; inspect overdue items table and edit rules.
- [x] **Backup & Restore (`/app/preferences-backup` — `BackupRestorePage` + `StorageFilesPanel`):**
  - [x] Arrow-key navigate all 5 tabs: `Manual`, `Offsite`, `Retention`, `Storage`, `Onboarding`.
  - [x] Launch **`SetupWizardModal`** from Onboarding; step through wizard with keyboard, test `Escape`/Cancel.
- [x] **PDF Accessibility (`/app/pdf-accessibility` — `PdfAccessibilityPage` + `PdfComplianceButton`):**
  - [x] Arrow-key navigate tabs: `Audit`, `Upload`; inspect audit results table and run PDF compliance check.
- [x] **Audit Log (`/app/audit` — `AuditLogPage`):** Filter by user/action/date, paginate results table.
- [x] **Staff Assistant (`AiAssistantBar`):** Open/expand assistant bar, submit prompt, navigate markdown/table output, collapse with `Escape`.
- [x] **Sidebar Controls (`CoreShell`):**
  - [x] Sidebar search/filter input (`menuFilter`).
  - [x] Expand/collapse module submenus and "Expand All / Collapse All" control.
  - [x] **Simple / Full** UI mode toggle and **Staff / Resident** view toggle.
  - [x] **Mobile Nav Drawer:** Resize to `< 768px`, open hamburger menu, tab through nav links, press `Escape` to close and return focus to hamburger button.

---

## Part 5: WCAG 2.1 Level A & AA Comprehensive Audit (App-Aware)

Automated tools (`axe-core`, Vitest, static checks) catch roughly 30–40% of issues. Use this section to verify **every WCAG 2.1 Level A & AA Success Criterion** against DocketHall's specific UI patterns.

### 5.1 Principle 1 — Perceivable

#### Text Alternatives & Time-Based Media
- [ ] **1.1.1 Non-text Content (A):**
  - [ ] Uploaded gallery photos (`GalleryPublicTab` / `GalleryManagePage`), blog cover images (`BlogPublicTab`), and custom city logos (`GeneralPrefsPage`) render meaningful `alt` text (and decorative icons/SVGs have `aria-hidden="true"` or empty `alt=""`).
  - [ ] Charts, status icons, QR codes on permits/agendas, and map pins (`FieldInspectorPage` Map tab) have accessible text alternatives or summary tables.
- [ ] **1.2.1–1.2.5 Audio & Video (A/AA) & 1.4.2 Audio Control (A):**
  - [ ] Any embedded or linked meeting recordings/livestreams (in `AgendasPublicTab`, `BlogPublicTab`, or `PagesPublicTab`) provide captions (1.2.2), transcripts/media alternatives (1.2.1/1.2.3), and audio description if needed (1.2.5).
  - [ ] No audio auto-plays for >3 seconds without a pause/stop/volume control (1.4.2). *(Mark N/A if no media is hosted/embedded.)*

#### Adaptable Structure & Input Purpose
- [ ] **1.3.1 Info & Relationships (A):**
  - [ ] Verify logical heading hierarchy (`h1` → `h2` → `h3` without skipped levels) on `/`, `/codification`, and `/app/*` workspaces (`PermitDetailWorkspace`, `AgendaDetailPage`). *(Automated 1.3.1 browser + AI-judge checks passed 2026-12-30 after fixing 4 heading/group findings in `AgendaContentsTab`, `QueueCard`, `NotificationEventRule`, and `Toolbar`.)*
  - [x] Data tables (`TransparencyPublicTab`, `UtilityAccountsTab`, `AuditLogPage`, `RecordsPublicTab`) use `<th scope="col">` / `<th scope="row">` and `<caption>` or `aria-label`.
  - [ ] Radio/checkbox groups (e.g., `CustomFieldsRenderer`, `PermitCatalogAdminPage`, `GeneralPrefsPage` homepage toggles) are grouped with `<fieldset>`/`<legend>` or `role="group"`.
- [ ] **1.3.2 Meaningful Sequence (A):**
  - [ ] DOM reading order matches visual layout in CSS Grid/Flexbox cards (City Services Grid, `PermitDetailWorkspace` columns, mobile nav drawer, and `ModalDialog`).
- [ ] **1.3.3 Sensory Characteristics (A):**
  - [ ] Instructions, help text (`HelpDocsPage`, `AgendaQuickGuideModal`), and validation hints do not rely solely on shape, size, color, or visual position (e.g., *"click the green button on the right"*).
- [ ] **1.3.4 Orientation (AA — *WCAG 2.1*):**
  - [ ] All public and `/app` views operate in both **portrait and landscape** on mobile/tablet without orientation lock or clipped controls.
- [x] **1.3.5 Identify Input Purpose (AA — *WCAG 2.1*):**
  - [x] Personal-data inputs (`AuthModal`, `SpeakerSignupSection`, `PermitApplyPage`, `MyAccountPage`, `ComplaintsPublicTab`, `PayBillsPublicTab`) include appropriate `autoComplete` attributes (`name`, `email`, `tel`, `street-address`, `postal-code`, `username`, `current-password`, `new-password`).

#### Distinguishable (Contrast, Reflow, Spacing, Hover/Focus)
- [ ] **1.4.1 Use of Color (A):**
  - [ ] Color is never the *only* indicator for status badges (`Pending`, `Approved`, `Overdue`), required fields, form errors, calendar event types (`CalendarPublicTab`), or chart series (`PermitsReportsPage`) — each pairs color with text, an icon, or a pattern.
- [x] **1.4.3 Contrast (Minimum) (AA):**
  - [x] Text and placeholders in default/built-in themes achieve **≥ 4.5:1** (normal text) and **≥ 3:1** (large text ≥ 18pt / 14pt bold) in automated browser checks (2026-12-30). *(Manual check still needed for custom **Theme** colors and **Hero Images** uploaded by a city in `GeneralPrefsPage`.)*
- [ ] **1.4.4 Resize Text (AA) & 1.4.10 Reflow (AA — *WCAG 2.1*):**
  - [x] At **320px CSS width** (or 1280px at **400% zoom**) and **200% text zoom**, verify **zero horizontal page-level scroll** across `/`, `/codification`, and `/app` forms. *(Passed automated checks 2026-12-30.)*
  - [ ] Grid form inputs (`.input`, `ParcelAutocompleteInput`, and **Linked Permits → Relationship `<select>`** in `PermitDetailWorkspace`) are not clipped and placeholders/selected values remain readable. *(Unchecked 2026-12-21: review found failures; code fixed, needs re-verification.)*
- [ ] **1.4.5 Images of Text (AA):**
  - [ ] No rasterized images of text are used where real styled text can be rendered (city logos exempt).
- [ ] **1.4.11 Non-text Contrast (AA — *WCAG 2.1*):**
  - [ ] UI component boundaries (input/select borders, checkboxes, radios, toggle switches in `ModulesPage`), focus indicators, icon-only buttons, and chart bars/lines achieve **≥ 3:1** contrast against adjacent backgrounds (including hover/active/focus states).
- [ ] **1.4.12 Text Spacing (AA — *WCAG 2.1*):**
  - [ ] Apply a text-spacing override (`line-height: 1.5`, paragraph spacing `2em`, `letter-spacing: 0.12em`, `word-spacing: 0.16em`) on `/`, `/codification`, `PermitApplyPage`, and `PermitDetailWorkspace`; verify no text overlaps or clips inside buttons, badges, tabs, or table cells. *(Automated 1.4.12 checks passed 2026-12-30; spot-check manually across custom themes.)*
- [x] **1.4.13 Content on Hover or Focus (AA — *WCAG 2.1*):**
  - [x] Tooltips/popovers (`TermTip`, `ActionGavel` hints, truncated-text tooltips) are **dismissible** via `Escape`, **hoverable** (pointer can move onto the tooltip without it vanishing), and **persistent** until dismissed or unfocused.

---

### 5.2 Principle 2 — Operable

#### Keyboard & Timing
- [ ] **2.1.1 Keyboard (A) & 2.1.2 No Keyboard Trap (A):**
  - [ ] Every interactive workflow works without a mouse, including `RichTextEditor` (toolbar + formatting + `Escape`), `ParcelAutocompleteInput`, file upload dropzones, date/color pickers (`GeneralPrefsPage`), and `FieldInspectorPage` checklists.
- [x] **2.1.4 Character Key Shortcuts (A — *WCAG 2.1*):**
  - [x] Confirm no single-character keyboard shortcuts fire globally outside text inputs without a mechanism to disable/remap them.
- [x] **2.2.1 Timing Adjustable (A):**
  - [x] Session/authentication timeouts warn users before expiry and allow extending the session without losing unsaved form data (e.g., long `PermitApplyPage` or `AgendaMinutesTab` edits).
- [ ] **2.2.2 Pause, Stop, Hide (A):**
  - [ ] Auto-updating/moving UI (`LiveVotingBoardModal` polling, `PublicAiAssistant` / `AiAssistantBar` streaming, Urgent Alert banners, or auto-advancing carousels) can be paused, stopped, or hidden without blocking page use.
- [x] **2.3.1 Three Flashes or Below Threshold (A):**
  - [x] Confirm no animation, loading indicator, or alert flashes more than 3 times per second.

#### Navigation, Focus & Page Structure
- [x] **2.4.1 Bypass Blocks (A):**
  - [x] Skip link works on `/`, `/codification`, and `/app`.
  - [x] Landmark regions (`<header>`, `<nav>`, `<main>`, `<footer>`, `<aside>`) are uniquely labeled when multiple exist (e.g., sidebar nav vs. breadcrumb nav vs. pagination nav).
- [x] **2.4.2 Page Titled (A):**
  - [x] `document.title` updates uniquely and descriptively on every route and tab change (`/agendas`, `/app/permits-review/<id>`, `/codification`, etc.). *(Passed automated browser + AI-judge checks 2026-12-30.)*
- [ ] **2.4.3 Focus Order (A):**
  - [ ] Focus moves logically on route transitions (e.g., `#pub-active-form-title` in `FormsPublicTab`, Agenda Detail heading, Back buttons returning focus to list triggers) and inside all modals/drawers.
- [ ] **2.4.4 Link Purpose (In Context) (A):**
  - [ ] Repeated table/card action links and buttons (`View`, `Edit`, `Delete`, `Download`, `Open`) include row-specific context in their accessible name (e.g., `aria-label="Edit Permit #2026-004"`).
- [ ] **2.4.5 Multiple Ways (AA):**
  - [ ] Users can reach content via at least two mechanisms (e.g., public tabs/sidebar navigation + `GlobalSearchBar` / `menuFilter` / breadcrumbs).
- [ ] **2.4.6 Headings and Labels (AA):**
  - [ ] Every section heading and form `<label>` clearly describes its topic or expected input (avoid generic labels like `"Value"` or `"Input"` without context).
- [x] **2.4.7 Focus Visible (AA) & *(WCAG 2.2 Bonus: 2.4.11 Focus Not Obscured)*:**
  - [x] Focus rings are clearly visible on all controls in default themes in automated browser checks (2026-12-30). *(Spot-check custom municipal themes manually.)*
  - [x] Tabbing through sticky headers, footers, and scrollable containers never hides the focused element behind a sticky header/banner or clips it via `overflow: hidden`.
  - [x] **Toast vs. Floating "Ask City Hall" Overlap:** Toast notifications do not cover or get covered by the floating "Ask City Hall" button (desktop & mobile), and the dismiss button remains clickable/focusable.

#### Pointer & Input Modalities
- [x] **2.5.1 Pointer Gestures (A — *WCAG 2.1*):**
  - [x] Any swipe, pinch-zoom, or drag-and-drop interaction (e.g., gallery lightbox swipe, agenda item reordering, map pan/zoom, file upload dropzones) has a single-click/button alternative.
- [x] **2.5.2 Pointer Cancellation (A — *WCAG 2.1*):**
  - [x] Buttons, links, and toggles fire on `click` / `mouseup` (not `mousedown` / `touchstart`) so users can drag off to cancel.
- [x] **2.5.3 Label in Name (A — *WCAG 2.1*):**
  - [x] For every button/link with visible text, its `aria-label` (if present) **contains the exact visible text** so voice-control users (Voice Control / Dragon) can activate it by speaking its visible label.
- [x] **2.5.4 Motion Actuation (A — *WCAG 2.1*):**
  - [x] Confirm no device-motion/shake-only actions exist (mark N/A if none).
- [ ] *(WCAG 2.2 Bonus — 2.5.8 Target Size Minimum / 2.1 AAA 2.5.5):* On mobile/touch emulation, verify icon buttons, close (`×`) buttons, pagination controls, and table row actions have ≥ 24×24px (ideally 44×44px) target/spacing so adjacent controls are not accidentally triggered.

---

### 5.3 Principle 3 — Understandable

- [x] **3.1.1 Language of Page (A) & 3.1.2 Language of Parts (AA):**
  - [x] `<html lang="...">` is set accurately on `index.html` and `app.html`; any inline foreign-language text uses a `lang` attribute.
- [ ] **3.2.1 On Focus (A) & 3.2.2 On Input (A):**
  - [ ] Focusing an element never triggers unexpected navigation, modal opening, or form submission.
  - [ ] Changing a `<select>`, checkbox, or radio button (e.g., table filters, rows-per-page, Simple/Full mode, Resident/Staff toggle) does not unexpectedly navigate away or submit destructive actions without warning.
- [ ] **3.2.3 Consistent Navigation (AA) & 3.2.4 Consistent Identification (AA):**
  - [ ] Public tab order, sidebar navigation order, and recurring icons/labels (`Edit`, `Delete`, `Download`, `Help`, `ActionGavel`) remain consistent across all modules.
- [ ] **3.3.1 Error Identification (A), 3.3.2 Labels or Instructions (A) & 3.3.3 Error Suggestion (AA):**
  - [ ] Required fields (`*` explained or `aria-required="true"`) and expected formats (dates, phone numbers, parcel IDs, password rules in `AuthModal` / `ChangePassword`) are shown **before** submission (3.3.2).
  - [ ] Submitting invalid data identifies the exact failing field in text (3.3.1) and provides actionable fix suggestions (3.3.3) — verify on `AuthModal`, `PermitApplyPage`, `SpeakerSignupSection`, `ComplaintsPublicTab`, and `FormsPublicTab`.
- [ ] **3.3.4 Error Prevention (Legal, Financial, Data) (AA):**
  - [ ] Financial payments (`PayBillsPublicTab`, `UtilityBillingWorkspace`, permit fees in `PermitDetailWorkspace`), destructive deletions (`ConfirmDialog`), and binding submissions (FOIA requests, permits, speaker signups) require confirmation, validation review, or are reversible.

---

### 5.4 Principle 4 — Robust

- [x] **4.1.1 Parsing / Unique IDs (A — *WCAG 2.1*):**
  - [x] Verify no duplicate `id` attributes exist in dynamic lists, repeatable `CustomFieldsRenderer` rows, or multiple open/closed dialogs.
- [ ] **4.1.2 Name, Role, Value (A):**
  - [ ] Custom interactive widgets expose accurate ARIA roles and states:
    - [x] Tabs (`aria-selected`, `aria-controls`, `aria-labelledby`).
    - [ ] Accordions, mobile nav drawer, and sidebar submenus (`aria-expanded`, `aria-controls`).
    - [x] `TermTip` info tooltips announce their description when focused (`aria-describedby` / `role="tooltip"`).
    - [x] `RichTextEditor` toolbar buttons expose `aria-pressed` formatting states and keyboard `Escape` behavior.
    - [x] `ParcelAutocompleteInput` exposes `role="combobox"` / `aria-expanded` / `aria-activedescendant` and announces option count.
    - [x] Invalid form fields set `aria-invalid="true"` and link error text via `aria-describedby`.
- [ ] **4.1.3 Status Messages (AA — *WCAG 2.1*):**
  - [ ] Error toasts (`role="alert"` / `aria-live="assertive"`) and success/info toasts (`role="status"` / `aria-live="polite"`) are spoken by VoiceOver/NVDA **without stealing focus**.
  - [ ] Route changes, search result counts (`GlobalSearchBar`, `CodeLibraryViewer`), loading spinners, and async saves announce status updates via live regions.

---

## Part 6: Non-HTML Documents, Motion & Conformance Matrix

- [ ] **Generated & Uploaded PDFs (WCAG 2.1 applies to downloadable documents):** the PDFs DocketHall makes have their own list of criteria in [`e2e/a11y/pdf_criteria.json`](../e2e/a11y/pdf_criteria.json), results in [the accessibility statement](ACCESSIBILITY_STATEMENT.md#pdf-files-that-dockethall-makes), and Matterhorn Protocol 1.1 results in [`e2e/a11y/matterhorn/RESULTS.md`](../e2e/a11y/matterhorn/RESULTS.md) (2026-12-30: 21/21 WCAG 2.1 + 2/2 WCAG 2.2 additions passed, 76/76 testable Matterhorn conditions passed). Uploaded files and `packet-print.pdf` (merged print packet with uploaded PDFs) are not covered by them.
  - [x] Verify **`/app/pdf-accessibility` (`PdfAccessibilityPage`)** audit and upload checks accurately flag untagged/inaccessible PDFs.
- [x] **Reduced Motion (`prefers-reduced-motion: reduce`):**
  - [x] Enable "Reduce motion" in OS/browser DevTools and verify smooth scrolling, drawers, modals, and toast transitions respect it.
- [ ] **Printed / Exported Views:**
  - [x] Spot-check browser Print Preview on City Code (`/codification`), Agenda Packet, and Finalized Minutes.
- [ ] **Conformance & Test Environment Log:**
  - [ ] Record browser + screen reader combinations tested — automated runs on 2026-12-30 covered Chromium (Playwright), Firefox (PDF keyboard), WebKit 27.2 + VoiceOver (macOS 26.6.2 VM), and Preview / Safari / Chrome for Testing (PDF VoiceOver). Windows screen readers (NVDA/JAWS), Adobe Acrobat, and physical phones still require manual testing before claiming full conformance.
