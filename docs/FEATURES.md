# DocketHall Feature Tour

**[Live Demo](https://demo.dockethall.com/)** · **[Project Website](https://www.dockethall.com/)** · **[Self-Hosting Guide](SELF_HOSTING.md)** · **[Back to README](../README.md)**

DocketHall pairs a **Public Services & Records Portal** with a modular **Staff & Council Workspace**, both built and tested for WCAG 2.1/2.2 AA and ADA Title II (see [Accessibility Statement](ACCESSIBILITY_STATEMENT.md)). Modules can be enabled or disabled individually under **Administration → Manage Modules** without losing stored data.

---

## 1. Public Municipal Portal (`/`, `/permits`, `/codification`)

Every public section and published record has a clean, bookmarkable URL:
- **Public Services Overview (`/`)**: Global search, customizable welcome banner, urgent emergency alert bar, city blog feed preview, **Transparency Snapshot** bar, and **Public Email Alerts** (self-service citizen subscriptions with one-click unsubscribe links).
- **Permits & Fees (`/permits`)**: Resident-friendly permit catalog with fees, required documents, permit status lookup, and one-click application launch.
- **City Code (`/codification`, also `/code`)**: Searchable chapters and nested sections with highlighted snippets, clickable cross-references (e.g. `§ 618.040`), section permalinks, per-section PDFs, and a **Full-Code Compiled PDF** with Table of Contents.

![Public Municipal Portal](screenshots/public-home.png)

| Public Permits & Fees (`/permits`) | Searchable City Code (`/codification`) |
| --- | --- |
| ![Public Permits Portal](screenshots/public-permits.png) | ![City Code Viewer](screenshots/public-code.png) |

---

## 2. Council Agendas, Packets & Live Meetings (`agendas`)

Built for city clerks to assemble packets quickly and satisfy open-meeting notice requirements:
- **Governing Bodies & Workflows**: Configurable boards/commissions, agenda sections, workflow categories, default meeting times/locations, **Councilmember Roster**, and **Open-Meeting Posting Notice Window** warnings with a **Proof-of-Posting Audit** badge (`Posted Xh before meeting`).
- **Multi-Format Packet Compilation**: Combine `.pdf`, `.docx`, `.xlsx`, `.pptx`, `.csv`, `.txt`, `.md`, `.png`, and `.jpg` attachments (or upload a pre-assembled single agenda PDF) with optional item cover sheets, continuous page numbers, and **Tagged PDF/UA accessibility** checks.
- **Live Meeting Mode**: Step-by-step in-meeting view with a **Public Comment Speaker Timer** (`2m` / `3m` / `5m`), **Call to Order / Adjourn** timestamping, and live **Motion / Second / Roll-Call Voting** that compiles straight into Draft Minutes.
- **Draft & Attested Minutes**: Generates watermarked `DRAFT` PDFs until marked **Approved**, which adds an **Official Clerk Attestation** & verification block.
- **Backlog & Cloning**: Reusable **Agenda Templates**, agenda **Cloning**, **Submission Backlog** (including recurring monthly/quarterly/annual items), and **Councilmember Item Submissions**.

| Agendas & Packet Management | Agenda Detail & Live Meeting Tools |
| --- | --- |
| ![Agendas List](screenshots/agendas-list.png) | ![Agenda Detail](screenshots/agenda-detail.png) |

![Agenda Todos and Backlog](screenshots/agenda-backlog.png)

---

## 3. Online Permitting, Inspections & Property Profiles (`permits`)

End-to-end permitting without third-party add-ons:
- **Configurable Permit Catalog**: Define permit types, uses, fee schedules, custom intake fields, and required documents.
- **Online Intake & Review**: Residents and contractors apply online (`/app/permits-apply`) and track status, staff messages, and receipts (`/app/my-permits`). Staff review applications through multi-department workflows and generate Permit/Receipt PDFs.
- **Field Inspector Mode**: Mobile-friendly inspection queue, checklist completion, and field notes.
- **Parcel / Property Profiles**: Unified property history linking permits, inspections, compliance programs, and code-enforcement complaints to each address.

| Permits Review Queue | Field Inspector Mode |
| --- | --- |
| ![Permits Review](screenshots/permits-review.png) | ![Field Inspector](screenshots/field-inspector.png) |

![Property Profile](screenshots/property-profile.png)

---

## 4. Contractor Licensing & Compliance Programs (part of `permits`)

- **Contractor Registry**: Track contractor licenses, liability insurance, and surety bonds—flagging expired or non-compliant contractors on applications and blocking issuance until resolved.
- **Recurring Compliance Programs**: Manage Rental, Short-Term Rental (STR), Fire, and Backflow inspection programs, with renewal bills made and emailed automatically 60 days ahead, reminders that staff can send for inspections due within 30 days, and generated Compliance Certificates.

| Contractor Licensing | Compliance Programs |
| --- | --- |
| ![Contractors](screenshots/contractors.png) | ![Compliance Programs](screenshots/compliance-programs.png) |

---

## 5. Additional Built-In Modules

- **City Code (`codification`)**: Chapter & section tree editor, bulk import & codify studio (PDF/URL/sync), full revision history, and compiled Full-Code PDF generation.
- **Public Records & FOIA (`records`)**: Searchable repository for contracts, resolutions, ordinances, and agreements (including direct promotion from finalized agenda items), expiration/renewal alerts, and a **FOIA / Data Requests** workflow.
- **Complaints, 311 & Work Orders (`complaints`)**: Anonymous, resident, and staff oral complaint intake, confidential complainant data isolation, investigation workbench, reinspection & Notice of Violation (NOV) deadline queue, and 311 Public Works work orders.
- **City Calendar (`calendar`)**: Municipal meeting and event calendar with `.ics` calendar feeds.
- **Reservations & Rentals (`reservations`)**: Facility catalog, online reservation requests, and recreation programs with registration and waitlists.
- **Spending Approvals (`spending`, off until a city turns it on)**: What the council approved for a purpose and a vendor, each later change of the limit, the invoices against it, and what is left. It is not accounting software.
- **Photo Gallery (`gallery`)**: Public photo albums.
- **Ask City Hall (`ai_assistant`)**: AI assistant for residents and staff. A person confirms every change it proposes.
- **Pick-a-Spot Reservations** (a module given to [particular cities](SELF_HOSTING.md#modules-made-for-one-city)): Residents choose numbered spots from a diagram (storage racks, pavilions, seats), pay online or by check, and get a permit when the map calls for one.
- **Website & Communications (`communications`)**: City Blog with RSS (`/api/blog/rss.xml`), Public Notices/Bids/Jobs, Custom Pages & Quick Links, a Fee Schedule that reads each fee from where it is charged, a weekly check for broken links and old pages, Dynamic Forms & Opinion Polls, and City Directory & FAQs.
- **Utility Billing (`utilities`) & Municipal Citations (`citations`)**: Manage water/sewer/trash bills, municipal code/parking citations, online payments, and hearing/contest requests.

| Utility & Citation Billing | Mobile-Responsive Workspace |
| --- | --- |
| ![Billing Management](screenshots/billing-manage.png) | ![Mobile Admin](screenshots/mobile-admin.png) |

---

## 6. Accessibility & PDF/UA Tooling

Built for WCAG 2.1/2.2 AA and ADA Title II (28 CFR Part 35, Subpart H), and checked by DocketHall's own automated, browser, VoiceOver, and AI-judge tests. See the [Accessibility Statement](ACCESSIBILITY_STATEMENT.md) for criterion-by-criterion results and known limitations:

- **Accessible-by-Default Interface**: Skip links, arrow-key `role="tablist"` navigation, focus-trapped dialogs with `Escape` dismissal and trigger focus return, keyboard-scrollable data tables, session timeout warnings (**Stay Signed In**), reflow/zoom checks at 320px / 400% zoom, `prefers-reduced-motion` and `forced-colors` CSS support, and live contrast warnings for custom municipal colors in **General & Branding**.
- **Tagged PDF/UA-1 Generation**: All 20 kinds of platform-generated PDFs (agenda packets, summaries, minutes, the full city code and individual sections, permits, receipts, certificates, violation notices, hearing letters, utility statements, reports, tax rolls, and form submissions) are produced as tagged WeasyPrint PDF/UA-1 output and checked with `veraPDF --flavour ua1` in CI.
- **Upload Checking & Remediation (`/app/pdf-accessibility`)**: Under the default **strict** publishing rule, PDF, Word, Excel, and PowerPoint files added to meeting packets, notices, the city code, and public records are checked before publishing. Failing files are refused unless an administrator records an audited reason, approves a web version, or marks an older item `archived_exempt`. Staff can audit stored files, triage older documents, create companion web versions with side-by-side preview, and handle public requests for accessible versions.
- **Published Self-Test Results**: DocketHall publishes its own automated, macOS VoiceOver, and AI-judge test results in the [Accessibility Statement](ACCESSIBILITY_STATEMENT.md) and [Matterhorn Protocol 1.1 results](../e2e/a11y/matterhorn/RESULTS.md). These are DocketHall's own tests on sample data — not an independent third-party audit, a VPAT 2.5 / Accessibility Conformance Report, or PDF/UA certification.

---

## 7. Administration, Security & Data Ownership

- **Manage Modules**: Toggle modules on or off per city without losing data.
- **Users, Roles & Audit Log**: Role-based access (`admin`, `council_member`, `admin_staff`, `non_admin_staff`, `applicant`, `read_only`) with per-user permission overrides and a full audit trail.
- **Full Backup, Offsite S3 & Restore**: Export and restore complete `.zip` archives (PostgreSQL + uploaded documents), or schedule automated S3/SeaweedFS offsite snapshots with downloadable snapshot history.

| Modular Administration | Backup & Restore |
| --- | --- |
| ![Manage Modules](screenshots/modules-admin.png) | ![Backup and Restore](screenshots/backup-restore.png) |
