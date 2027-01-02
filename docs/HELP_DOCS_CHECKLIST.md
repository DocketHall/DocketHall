# DocketHall help and documentation checklist

**Date:** 2026-12-22
**Reviewed on:** branch `feat/public-portal-color-footer`, at `e0730723`
**Goal:** complete, accurate help for residents, council members, staff, administrators and operators, reachable from the screen where the question comes up.

## Approval gates

Boxes checked against the code on 2026-12-30.

Steps 2 to 4 were approved together on 2026-12-22, so there is no stop between them. The gate checks still apply.

| Step | What it delivers | Status |
| --- | --- | --- |
| **1. Foundation** | Guides as files, a better viewer, tests, wrong names fixed, two sample guides | Approved 2026-12-22 |
| 2. Access | Public `/help` page, a "?" on every screen | Mostly done; see the open boxes |
| 3. Content | All the guides | Written; Gate 3 is open |
| 4. Extras | Screenshots, AI assistant, public docs site | Approved, in progress |

## Where things stood before step 1

- There are **7 built-in guides** and about 60 screens.
- Guides live in `api/app/docs.py` as `_SEED_DOCS` and are copied into `core_help_docs` with `ON CONFLICT (slug) DO NOTHING`. **A fix to a built-in guide never reaches an install that already has it.**
- `GET /api/docs/public` exists, but no page in `web/src/` calls it. **Residents cannot read the guides.**
- In the workspace, help is reached only through the account menu (**Help & Docs**, `/app/help`).
- The viewer (`web/src/core/HelpDocsPage.jsx`) has its own small Markdown renderer: no images, tables, links between guides or links to a section. `react-markdown` and `remark-gfm` are already dependencies.
- Help text is kept in four places that can drift apart: the guides, `core/GettingStartedCard.jsx`, `modules/agendas/AgendaQuickGuideModal.jsx` and the glossary in `modules/permits/TermTip.jsx` (5 terms).
- The AI assistant has no tool for reading help.
- There are no built-in guides for utilities, citations, licensing and compliance, forms and polls, blog, notices, directory, gallery, pages or the AI assistant. Public records get two sentences.

You have no production installs as of 2026-12-22, so changing how guides are stored is cheap now.

## Rules for every guide

These apply to all steps.

### Writing

- Organize by **role and task**, not by module.
- One task per how-to. Title it with what the reader wants to do ("Publish a meeting agenda").
- Plain language: about 8th grade for resident guides. Short sentences, "you", present tense.
- Menu, button and field names in **bold**, spelled exactly as on screen.
- Link every page or menu entry a step mentions, as `[**Manage Agendas**](/app/agendas)`. Buttons are not links.
- Do not state a legal deadline or requirement as fact unless it is cited or the city sets it. Say where the city's rule is configured.
- Steps must make sense without the screenshot.
- Use only invented people, addresses and amounts (the demo city).

### Accessibility (WCAG 2.1 AA)

- Alt text on every image.
- Headings in order, with no skipped levels.
- Link text that says where it goes.
- Tables only for tabular data, with header cells.
- No meaning carried by color or position alone.

### Verifying

- Write each how-to by **doing the task in the running app**, signed in with the role the guide is for. Code alone is not enough.
- Record any bug or confusing screen found on the way. Do not document around it silently, and do not fix it in the same change.

### How-to template

```markdown
---
slug: publish-agenda
title: Publish a meeting agenda
category: Agendas & Meetings
audience: staff          # all | public | council | staff | admin
routes: [agendas]        # screens whose "?" opens this guide
sort_order: 30
---

One sentence: what this does and when you would do it.

## Who can do this
Role and permission. Module or feature that must be turned on.

## Before you start
What must already exist.

## Steps
1. ...

## What happens next
Who is emailed, what becomes public, what is locked.

## How to undo it
Or say plainly that it cannot be undone.

## If something goes wrong
The error message as shown, and what to do.

## Related
Links to other guides.
```

Every how-to has all of these headings. Write "Nothing to do" rather than dropping one.

---

## Step 1: Foundation — done

On branch `feat/help-docs-foundation`.

### Guides as files

- [x] Put built-in guides in `api/app/help_docs/`, one Markdown file each, with the front matter above. (Not `docs/help/`: the API image only copies `api/`.)
- [x] Make sure the API image contains them, and that the deployed app can read them.
- [x] Read built-in guides from the files, so they update with each release.
- [x] Keep the database only for what a city adds or changes. A city's version of a built-in guide replaces it, and can be reverted to the built-in.
- Dropped: carrying over old rows. All databases are test data, so the guides use a new table, `core_help_guides`.
- Changed: built-ins can be edited, unpublished or reverted, but not deleted.
- [x] Keep the current behavior: audience filtering on the server, `settings.manage` to edit, demo mode read-only, audit entries, backup and restore.
- [x] Show city staff when a built-in guide changed after they customized it.
- [x] Move the text of the 7 existing guides into files.

### Viewer

- [x] Replace the custom renderer with `react-markdown` and `remark-gfm` (tables, images, links).
- [x] Keep links and images safe: no raw HTML, only allowed URL schemes.
- [x] Give each guide and heading its own URL, such as `/app/help/publish-agenda#steps`.
- [x] Add links between guides, a table of contents for long guides, and a print view.

### Fix what is wrong in the existing guides

- [x] "My Proposed Items" → **My Submissions** (`modules/agendas/CouncilPage.jsx`).
- [x] "Administration → General Preferences" → **General & Branding**.
- [x] "Integrations" → **Email & Integrations**.
- [x] "Todos & Backlog" → the menu says **Proposals**. Confirm which screen is meant.
- [x] "Click **Finalize Agenda**": no control with that name was found. Find how an agenda is finalized and describe that.
- [x] Check every other menu path, button name and role name in the 7 guides against the running app. (Bold names are checked by test; not every screen was exercised.)

### Tests

- [x] Front matter is present and valid, and slugs are unique.
- [x] No broken links between guides, and no missing images.
- [x] Every image has alt text.
- [x] Every how-to has the template headings.
- [x] Every name in `routes` is a real screen.
- [x] Every screen has a guide. Start with a list of screens not yet covered. The list may only shrink, and must be empty at the end of step 3.
- [x] Menu and button names in bold exist in the app's source. This does not prove the name is on the screen the guide says.
- [x] Add to `AGENTS.md`: a change to a screen updates its guide in the same pull request.

### Two sample guides

To agree on voice and depth before writing the rest.

- [x] Resident: **Apply for a permit**.
- [x] Clerk: **Publish a meeting agenda**.

### Gate 1: review before step 2

- [ ] Both full test suites pass (`./scripts/test-docker.sh`; `cd web && npm test && npm run build`).
- [ ] An edit to a built-in guide file shows up after redeploying over an existing database.
- [ ] A city's customized guide survives that redeploy.
- [ ] You have read the two sample guides and approved the voice, depth and template.

---

## Step 2: Access

- [x] Public help page at `/help`: no sign-in, only `all` and `public` guides, searchable, works on a phone.
- [x] Link it from the public header or footer, and from the resident account menu.
- [x] A "?" on every workspace screen that opens that screen's guide, chosen by `routes`.
- [ ] The same on public pages.
- [ ] A visible **Help** entry in the workspace navigation, in addition to the account menu.
- [x] Better search: match words in any order, rank titles first, show a snippet.
- [ ] Error messages and empty states link to the guide that fixes them.
- [x] Turned-off modules and features hide their guides.
- [ ] Point `GettingStartedCard` and the agenda quick guide at the guides, so the text lives in one place.
- [ ] Grow the glossary and use `TermTip` where jargon appears.

### Gate 2: review before step 3

- [ ] A signed-out resident can find and read a guide from the public home page.
- [ ] Keyboard and screen reader checks pass on `/help` and the "?" control.
- [ ] Both full test suites pass.

---

## Step 3: Content

Work in the order below. Each group can be its own pull request. A tick means that a guide for it exists, not that somebody did the task in the running app (Gate 3). The lists come from the menus and module settings, so correct them as each screen is exercised.

### 3a. Residents

- [x] Create an account, sign in, reset a password, update your details
- [x] Apply for a permit *(sample written in step 1)*
- [x] Track a permit, answer a request for changes, schedule or see inspections
- [x] Pay a permit fee, utility bill or citation; find a receipt
- [x] Contest a citation or request a hearing
- [x] Report a problem (service request) and file a code complaint, including anonymous and confidential filing
- [x] Check on a report under **My Reports**
- [x] Reserve a facility; buy or pick a spot from a diagram; change or cancel
- [x] Register for a program
- [x] Register as a contractor and keep insurance and licenses current
- [x] Request public records
- [x] Find meetings, agendas and minutes; sign up to speak
- [x] Search the city code
- [x] Subscribe to and unsubscribe from alerts; add the calendar to your own
- [x] Fill in a form or answer a poll
- [x] Ask City Hall (the public AI assistant), and what it cannot do

### 3b. Administrators

- [x] Set up a new city: one checklist, in order
- [x] General and branding (name, logo, colors, alert banner, footer)
- [x] Users, roles and permissions, including a table of who can do what
- [x] Single sign-on
- [x] Turn modules and features on and off
- [x] Email and integrations, webhooks
- [x] Online payments and billing
- [x] AI assistant setup, and what is sent to the provider
- [x] SLA and escalations
- [x] PDF accessibility
- [x] Audit log
- [x] Backup and restore, and how to test a restore
- [x] Yearly and staff-turnover tasks

### 3c. Clerk and council

- [x] First-day tutorial for a clerk
- [x] Agenda preferences and templates
- [x] Build an agenda and packet; import an agenda
- [x] Publish a meeting agenda *(sample written in step 1)*; amend or cancel one
- [x] Work the submission backlog
- [x] Run a live meeting: roll call, motions, votes, speaker queue
- [x] Write, approve and publish minutes
- [x] Action items
- [x] Council: read a packet, propose an item, vote in a live meeting
- [x] City code: add, import, amend and publish; fix import problems
- [x] Contracts and resolutions
- [x] Answer a records request

### 3d. Permits, inspections and licensing

- [x] First-day tutorials for a permit reviewer and an inspector
- [x] Permit preferences: types, fees, fields, required documents
- [x] Review queue: assign, request changes, approve, deny, issue, close
- [x] Payments, fee adjustments, escrow and refunds
- [x] Field Inspector Mode, including working offline
- [x] Property and parcel profiles
- [x] Reports and revenue
- [x] Contractors and licenses
- [x] Rental and fire compliance
- [x] Recurring renewals
- [x] License and other fees

### 3e. Complaints and work

- [x] 311 and code preferences
- [x] Complaint queue and investigations
- [x] Notices of violation and hearings
- [x] Work orders
- [x] Assets and preventive maintenance
- [x] Complaint log book, and what is withheld

### 3f. Finance: utilities and citations

- [x] First-day tutorial for finance
- [x] Rates and city rules
- [x] Accounts and transfers
- [x] Meter readings, billing and CSV import
- [x] Late fees and tax roll
- [x] Statements and ledger
- [x] Issue a citation and use the ledger
- [x] Contests and hearings
- [x] Citation CSV import and late fees
- [x] GL reconciliation

### 3g. Website, calendar and reservations

- [x] Blog and articles, comment moderation
- [x] News, notices, bids and jobs
- [x] Directory, locations, boards and commissions, public FAQs
- [x] City pages and quick links
- [x] The fee schedule
- [x] The website check
- [x] Links from another website
- [x] Forms and opinion polls
- [x] Albums and photos
- [x] City events and programs
- [x] Reservable facilities, spot maps, sale periods and orders
- [x] Review reservations and rentals

### 3h. Reference and operators

- [x] Each settings screen: every field, its default and its effect
- [x] Statuses for permits, complaints, agendas, citations and bills, and what moves between them
- [x] Emails the system sends: trigger and recipient
- [x] Error messages and what to do
- [x] Glossary
- [x] Keyboard shortcuts and accessibility features
- [x] Operators: install, upgrade, back up, restore, troubleshoot (build on `docs/SELF_HOSTING.md`; link, do not copy)

### Gate 3: review before step 4

- [x] The list of uncovered screens is empty.
- [ ] Every how-to was performed in the app with the right role.
- [ ] Findings from writing are listed for you to triage.
- [ ] Someone who has not used DocketHall completes three tasks using only the guides: one resident, one clerk, one administrator.
- [ ] Both full test suites pass.

---

## Step 4: Extras

- [x] Script that regenerates screenshots from the demo city (`web/scripts/help-screenshots.mjs`). No guide has a screenshot yet.
- [x] AI assistant tool that searches the guides, answers from them and links the source, limited to the reader's audience.
- [ ] Publish the same files on dockethall.com.
- [x] "Was this helpful?" on each guide, and a log of searches that found nothing.
- [ ] Short videos, only for tasks that text handles badly, each with captions and a transcript.
- [ ] Translations, if a city needs them.

### Gate 4: done

- [ ] The assistant answers ten sample questions correctly and cites the right guide.
- [ ] Screenshots regenerate with one command.
- [ ] Both full test suites pass.
