# DocketHall UI Modernization, Consistency & WCAG 2.1 AA Implementation Checklist

> **Archived 2026-12-21. Do not work from this list.** Several unchecked items are already done, and it describes `/portal`, which no longer exists. See [`UI_REVIEW.md`](../UI_REVIEW.md) for the current state. Items here that `UI_REVIEW.md` does not mention have not been rechecked.

**Target Standard:** Full WCAG 2.1 Level A & AA Compliance (plus existing WCAG 2.2 AA & ADA Title II guards)  
**Scope:** Public Storefront (`/`), Standalone Portals (`/portal`, `/code`), and Authenticated Resident & Staff Workspace (`/app`)

---

## Executive Summary

DocketHall already shares a strong conceptual parallel with **modern storefront**: residents visit City Hall online to **"shop" for municipal services**—browsing categories, comparing options (permit types, park pavilions, programs), checking prices/fees and turnaround times, adding applications or bills to their queue, and checking out or tracking status. DocketHall even contains early storefront primitives in `web/app.css` (`.store-hero`, `.btn.pill`, `.permit-apply-layout`, `.permit-summary-card`, `.step-pills`) and `web/src/modules/permits/PermitApplyPage.jsx` ("What Are You Trying to Do?").

However, a full codebase review across all **134 non-test JSX files** and `web/app.css` identified three major areas to address:

1. **WCAG 2.1 Level A & AA Gaps:** While DocketHall has strong automated guards (`web/src/test/rules/`, `web/src/core/__tests__/axeAudit.test.jsx`, `e2e/a11y-site-audit.mjs`, and tagged PDF/UA-1 enforcement), code inspection uncovered specific Level A/AA defects—including skipped heading levels (`h1` → `h3`), duplicate `<h1>` elements on `/codification`, a duplicate `<GlobalSearchBar>` rendered on `/`, color-only calendar event chips, `< 3:1` non-text borders on interactive cards, 320px reflow overflow in `LiveVotingBoardModal`, unpaused 3-second live-region polling, inconsistent required-field labeling, and loading states missing `role="status"`.
2. **Cross-Application UI Inconsistencies:** DocketHall currently ships **four divergent top headers and auth experiences** (`/`, `/portal`, `/code`, `/app`), splits modals between **18 `<ModalDialog>` instances and 10 native `<dialog>` elements**, references undefined CSS badge classes (`.badge.final`, `.badge.review`) while overusing `.badge.draft` (amber warning color) for neutral metadata, leaves design-system classes in `web/app.css` unused (`.page-breadcrumb` has 0 usages; `.skeleton` has 1 usage; `.empty-state` is defined twice and used in only 3 files), and mixes custom pagination in `portal.jsx` with `<Pagination />` elsewhere.
3. **modern storefront UX Translation & the 9-Dots Launcher:** Adopting modern storefront clean sticky top utility bar, omnipresent search, always-visible category filter chips, merchandising-grade service spec cards, pre-login "Help Me Choose" & comparison tables, sticky action bars, doormat footer, and a **9-Dots "City Services & Apps" Launcher** will unify the entire platform into a cohesive, intuitive civic storefront.

---

## Part 1: Full WCAG 2.1 (Level A & AA) Validation & Remediation Checklist

> **Baseline:** Existing automated suites already verify skip links, `role="tablist"` roving tabindex, `autoComplete` on email/tel/password inputs, `target="_blank"` new-tab announcements, theme preset contrast, and scrollable table regions. Implement every item below to achieve complete, defect-free WCAG 2.1 Level A & AA conformance.

### 1.1 Principle 1 — Perceivable

- [ ] **[WCAG 1.1.1 — Non-text Content (A)] Eliminate redundant image `alt` text on blog/article cards**
  - **Files:** `web/src/public/PublicHomeWidgets.jsx` (lines 389, 467), `web/src/modules/blog/BlogPublicTab.jsx` (line 711).
  - **Issue:** Card cover `<img>` tags set `alt={p.title}` immediately above an `<h3>` button/link containing `{p.title}`, causing screen readers to announce every post title twice.
  - **Implementation Detail:** Set `alt={p.image_alt || ''}` (and `aria-hidden={p.image_alt ? undefined : 'true'}`) on card thumbnail images when adjacent to the post title heading; keep descriptive `alt={detail.post.image_alt || detail.post.title}` only on the standalone hero image inside the full post detail reader (`BlogPublicTab.jsx:559`) or add an optional `image_alt` column/field in `BlogManagePage.jsx`.

- [ ] **[WCAG 1.1.1 — Non-text Content (A)] Provide accessible text summaries for SVG route and parcel maps**
  - **Files:** `web/src/modules/permits/FieldInspectorPage.jsx` (line 593), `web/src/modules/permits/PropertyProfilePage.jsx` (line 472).
  - **Issue:** Both `<svg role="img" aria-label="...">` maps render dynamic spatial pins/polygons without a linked `aria-describedby` summary of pin count or active selection.
  - **Implementation Detail:** Add a `<title>` / visually hidden summary element linked via `aria-describedby` announcing the number of mapped stops/parcels and ensure every map pin selection is mirrored 1:1 by keyboard-accessible list buttons below/beside the SVG.

- [ ] **[WCAG 1.3.1 — Info & Relationships (A) / 2.4.6 — Headings and Labels (AA)] Fix skipped heading levels (`h1` → `h3`) across public tabs**
  - **Files:**
    - `web/src/home.jsx` (line 935 renders `<h1>{activeTabHeading}</h1>` for active public tabs)
    - `web/src/public/CalendarPublicTab.jsx` (lines 274, 305 jump from `<h1>` directly to `<h3>`)
    - `web/src/public/ComplaintsPublicTab.jsx` (sub-views jump from `<h1>` directly to `<h3>`)
    - `web/src/public/DirectoryAndNoticesPublicTabs.jsx` (lines 125, 142, and resource/board/FAQ sections jump from `<h1>` directly to `<h3>`)
    - `web/src/public/CivicRecordsPublicTabs.jsx`:
      - `PermitsPublicTab` (line 74 renders `<h3>General Instructions</h3>` *before* line 103 `<h2>Search Permits & Apply Online</h2>`)
      - `RecordsPublicTab` (line 274 renders `<h3>` with no `<h2>` on the tab)
      - `TransparencyPublicTab` (lines 510, 544, 578 render `<h3>` cards directly under `<h1>Performance Dashboard</h1>` with no `<h2>`)
    - `web/src/public/PayBillsPublicTab.jsx` (line 246 modal uses `<h3>` while top card has no `<h2>`)
  - **Implementation Detail:** Promote top-level card/section headings inside every public tab from `<h3>` to `<h2>`, and promote nested sub-headings (`<h4>`, e.g., `SpeakerSignupSection.jsx`, `CalendarPublicTab.jsx`, `DirectoryAndNoticesPublicTabs.jsx`) to `<h3>` so every route follows a strict `h1` → `h2` → `h3` outline.

- [ ] **[WCAG 1.3.1 — Info & Relationships (A)] Fix duplicate `<h1>` when City Code is viewed on `/codification`**
  - **Files:** `web/src/home.jsx` (line 935), `web/src/modules/codification/CodeLibraryViewer.jsx` (cover/chapter/section headings), `web/src/public/CivicRecordsPublicTabs.jsx` (`CodePublicTab`, line 170).
  - **Issue:** `home.jsx` renders `<h1>City Code</h1>` when `activeTab === 'codification'`, and `CodeLibraryViewer` also renders `<h1>` inside the reader pane—resulting in two `<h1>` headings on `/codification` (unlike standalone `/code` where `code.jsx` has no outer `<h1>`).
  - **Implementation Detail:** Pass `standalone={false}` (already passed by `CodePublicTab`) into `CodeLibraryViewer` to demote internal reader headings by one level (`<h2>` for cover/chapter/section title, `<h3>` for subsections) when embedded inside `home.jsx`, or suppress the outer `home.jsx` `<h1>` when `activeTab === 'codification'`.

- [ ] **[WCAG 1.3.1 — Info & Relationships (A)] Fix skipped heading levels (`h1` → `h3`) in `/app` workspace views**
  - **Files:** `web/src/core/GeneralPrefsPage.jsx` (`.settings-section-meta h3` rendered directly under `<h1>` without an enclosing `<h2>`), `web/src/modules/complaints/ComplaintsSecondaryTabs.jsx` (`<h3>` directly under page `<h1>`), `web/src/modules/records/FoiaRequestsTab.jsx` (`<h3>` directly under page `<h1>`).
  - **Implementation Detail:** Add a semantic `<h2>` (visible or `.sr-only` matching the active tab panel title) at the top of each tab panel, or promote top-level section headings inside tab panels to `<h2>`.

- [ ] **[WCAG 1.3.1 — Info & Relationships (A)] Fix orphaned `<label htmlFor>` pointing to `hidden` file input and missing `<table>` accessible name**
  - **Files:**
    - `web/src/modules/agendas/CouncilPage.jsx` (lines 210–232): `<label id="cs-files-lbl" htmlFor="cs-files">` targets `<input id="cs-files" type="file" hidden />` (`display: none !important`), leaving `#cs-drop-zone` (`role="button" tabIndex={0}`) without the label context. Add `id="cs-files-label"` to the label and `aria-labelledby="cs-files-label cs-drop-zone"` on `#cs-drop-zone` (or replace `hidden` with `className="sr-only"` and `tabIndex={-1}`).
    - `web/src/modules/permits/PermitCatalogAdminPage.jsx` (line 1128): Add `aria-label="Valuation fee brackets"` (or `<caption className="sr-only">`) directly to the `<table>` element inside `.table-scroll`, matching every other data table in the application.

- [ ] **[WCAG 1.4.1 — Use of Color (A)] Add non-color indicators to public calendar event chips**
  - **File:** `web/src/public/CalendarPublicTab.jsx` (lines 235–265).
  - **Issue:** Monthly calendar grid chips differentiate `meeting` (blue `#eff6ff`/`#1d4ed8`), `reservation` (red `#fef2f2`/`#991b1b`), and `event` (green `#ecfdf5`/`#065f46`) **by color alone** in visible text; the category name only exists in a native `title` attribute (unreachable on touchscreens and keyboard-only navigation).
  - **Implementation Detail:** Prepend a compact visible text badge or distinct icon + screen-reader prefix on each chip (e.g., `Mtg:`, `Booked:`, `Event:`) and add a small legend row above the calendar grid.

- [ ] **[WCAG 1.4.10 — Reflow (AA)] Fix 320px horizontal overflow in `LiveVotingBoardModal` and narrow flex inputs**
  - **Files:**
    - `web/src/public/LiveVotingBoardModal.jsx` (line 132): `gridTemplateColumns: 'repeat(3, minmax(110px, 1fr))'` with `.75rem` gaps requires `354px + dialog padding`, overflowing a `320px` (400% zoom) viewport. Change to `repeat(auto-fit, minmax(min(100%, 92px), 1fr))`.
    - `web/src/public/PayBillsPublicTab.jsx` (line 127: `minWidth: 260`), `web/src/public/PublicHomeWidgets.jsx` (`NotifyMeCard` line 284: `minWidth: 260`), `web/src/portal.jsx` (lines 136, 224: `minWidth: 220`). Wrap fixed `minWidth` inline styles with `min(100%, 260px)` so containers never overflow inside padded cards at `320px` viewport width.

- [ ] **[WCAG 1.4.11 — Non-text Contrast (AA)] Upgrade `< 3:1` interactive card/button borders**
  - **Files:**
    - `web/src/public/PublicHomeWidgets.jsx` (line 150 `GlobalSearchBar` result buttons and line 203 `TransparencySnapshotBar` metric buttons: `border: '1px solid #e2e8f0'`, `background: '#f8fafc'` against `#ffffff` = **1.31:1**).
    - `web/src/modules/permits/PermitApplyPage.jsx` (line 354 project-goal bucket buttons: `border: '1px solid var(--cd-border)'` `#d9e2ec` against `#ffffff` = **1.35:1**).
    - `web/app.css` (line 160 `.card.service-tile`: `border: 1px solid #cbd5e1` against `#ffffff` = **1.54:1**).
    - `web/src/public/LiveVotingBoardModal.jsx` (line 26 pending vote card: `border: '#475569'` against `#1e293b` = **1.98:1**).
  - **Implementation Detail:** Introduce a semantic CSS token `--cd-border-interactive: #64748b` (**4.76:1** on `#ffffff`, **4.43:1** on `#f8fafc`) or `#94a3b8` (**2.56:1**—use `#64748b` / `#7b8794` for ≥ **3.0:1**) for clickable cards/tiles/buttons, and `#64748b` / `#94a3b8` (**4.78:1** on `#1e293b`) on dark surfaces in `LiveVotingBoardModal`.

### 1.2 Principle 2 — Operable

- [ ] **[WCAG 2.1.1 — Keyboard (A) / 2.4.3 — Focus Order (A)] Remove duplicate `<GlobalSearchBar>` on Public Homepage**
  - **File:** `web/src/home.jsx` (lines 567 and 616).
  - **Issue:** When `!branding.has_hero_image`, `<GlobalSearchBar onSelectTab={selectTab} />` is rendered inside `.store-hero` (line 567) **and rendered a second time** immediately below `.store-hero` / demo banner (line 616), forcing keyboard and screen-reader users to tab through duplicate search forms.
  - **Implementation Detail:** Delete the redundant line 616 `{!branding.has_hero_image && <GlobalSearchBar onSelectTab={selectTab} />}`.

- [ ] **[WCAG 2.2.2 — Pause, Stop, Hide (A)] Add Pause/Live auto-refresh toggle to `LiveVotingBoardModal`**
  - **File:** `web/src/public/LiveVotingBoardModal.jsx` (lines 54–59, 106–109).
  - **Issue:** Polls `/api/agendas/public/${agendaId}/live-board` every **3 seconds** via `setInterval` and updates two `aria-live="polite" aria-atomic="true"` containers without any way for screen-reader or cognitive-accessibility users to pause auto-updating announcements.
  - **Implementation Detail:** Add a `[paused, setPaused]` state and a `<button type="button" className="btn sm" aria-pressed={paused} onClick={() => setPaused(v => !v)}>{paused ? 'Resume Auto-Update' : 'Pause Auto-Update'}</button>` next to `Refresh` and `Close`. Skip the interval timer when `paused` is `true` or `document.hidden` is `true`.

- [ ] **[WCAG 2.4.3 — Focus Order (A) / 3.3.1 — Error Identification (A)] Keep submit enabled with live validation hint in `PermitLookupCard`**
  - **File:** `web/src/portal.jsx` (lines 213–240).
  - **Issue:** `"Check Status"` disables the submit button when `q.trim().length < 2` (`disabled={busy || q.trim().length < 2}`), giving no explanation to keyboard or screen-reader users, unlike `GlobalSearchBar` which keeps Search enabled and announces `"Enter at least 2 characters to search."` via `role="status"`.
  - **Implementation Detail:** Remove `q.trim().length < 2` from `disabled`, validate on submit, and render a `role="status"` hint + `aria-describedby` message when `< 2` characters are submitted; also add `role="status" aria-live="polite"` around the search results container.

- [ ] **[WCAG 2.4.4 — Link/Button Purpose in Context (A)] Add row-specific `aria-label` to repeated contractor upload buttons**
  - **File:** `web/src/modules/permits/ContractorsManagePage.jsx` (lines 212–219).
  - **Issue:** Every contractor row renders an identical `+ Upload / Replace Doc` button with no contractor name in its accessible label.
  - **Implementation Detail:** Add `aria-label={`+ Upload / Replace Doc for ${c.business_name}`}` (preserving visible button text at the start to satisfy **WCAG 2.5.3 Label in Name**).

- [ ] **[WCAG 2.5.5 / 2.2 SC 2.5.8 — Touch & Pointer Target Ergonomics] Increase compact header/table action hit areas on mobile/touch**
  - **File:** `web/app.css` (line 228: `button.btn.sm { padding: .3rem .6rem; font-size: .82rem; min-height: 26px; }`).
  - **Implementation Detail:** Increase `.btn.sm` `min-height` to `32px` on desktop and `40px`–`44px` inside `@media (pointer: coarse), (max-width: 820px)` so compact actions (`Edit`, `Open`, `Resolve`, `Prev`/`Next`, `ActionMenu` `⋯`) provide comfortable motor-accessible targets without crowding desktop tables.

### 1.3 Principle 3 — Understandable

- [ ] **[WCAG 3.1.1 / 3.1.2 — Language of Page & Parts (A / AA)] Complete or clean up partial `PUBLIC_I18N` scaffolding**
  - **File:** `web/src/home.jsx` (lines 130–233).
  - **Issue:** `PUBLIC_I18N` defines 10 translated strings (`es`, `fr`, `so`, `hmn`), while `const lang = 'en'` is hardcoded on line 232.
  - **Implementation Detail:** Either wire up a real public language selector that updates `document.documentElement.lang = lang` (and wraps partial translated regions in `lang={lang}` when mixed with English user-authored content) **or** keep `lang="en"` clean until full string externalization is ready so mixed-language attributes never desync from `<html lang>`.

- [ ] **[WCAG 3.3.2 — Labels or Instructions (A)] Replace placeholder-only labels with visible `<label>` elements and standardize required-field indicators**
  - **Files:**
    - `web/src/public/CivicRecordsPublicTabs.jsx` (lines 304–307 FOIA request form: 4 inputs rely solely on `aria-label` + `placeholder="Your Name *"` with no visible `<label>`—once a user types, the label and `*` vanish, impairing cognitive accessibility).
    - `web/src/public/PublicHomeWidgets.jsx` (`NotifyMeCard` lines 318–335: email and phone inputs lack visible `<label>` tags).
    - `web/src/public/PayBillsPublicTab.jsx` (line 119: lookup input lacks visible `<label>`).
    - Across forms (`AuthModal.jsx`, `PermitApplyPage.jsx`, `CalendarPublicTab.jsx`, `ComplaintsPublicTab.jsx`): standardize required fields so every form with required inputs displays a brief legend (`Fields marked with * are required`), sets `required` / `aria-required="true"`, and pairs validation errors with `aria-invalid="true"` + `aria-describedby` + actionable fix suggestions (**WCAG 3.3.3**).

### 1.4 Principle 4 — Robust

- [ ] **[WCAG 4.1.2 — Name, Role, Value (A)] Add `aria-controls` to collapsible sidebar navigation groups**
  - **File:** `web/src/core/CoreShell.jsx` (lines 935–948 and 998–1010).
  - **Issue:** `.nav-parent` buttons declare `aria-expanded={isOpen}` / `aria-expanded={grpOpen}` without `aria-controls` linking to the conditionally rendered `.nav-submenu` container ID.
  - **Implementation Detail:** Assign `id={`submenu-${mod.id}`}` / `id={`submenu-${grp.id}`}` to each `.nav-submenu` and set `aria-controls={isOpen ? `submenu-${mod.id}` : undefined}` on the corresponding `.nav-parent` button.

- [ ] **[WCAG 4.1.3 — Status Messages (AA)] Add `role="status"` / `aria-live="polite"` to all async loading indicators and live filter counts**
  - **Files:**
    - Missing `role="status"` on loading placeholders: `web/src/core/CoreShell.jsx` (lines 1116, 1125), `web/src/modules/agendas/AgendaPrefsPage.jsx` (lines 401, 486), `web/src/modules/agendas/ImportAgendaDialog.jsx` (line 109), `web/src/modules/complaints/ComplaintLogPage.jsx` (line 105), `web/src/modules/permits/FieldInspectorPage.jsx` (line 660), `web/src/public/CalendarPublicTab.jsx` (line 178), `web/src/public/DirectoryAndNoticesPublicTabs.jsx` (line 120).
    - Missing live result-count announcements on filterable public catalogs: `PermitsPublicTab` (`CivicRecordsPublicTabs.jsx:117`), `RecordsPublicTab` (`CivicRecordsPublicTabs.jsx:247`), `DirectoryPublicTab` (`DirectoryAndNoticesPublicTabs.jsx:95`), and `portal.jsx` (`Search Permits and Apply Online`, line 163). Add a polite live region (debounced 300ms) announcing `"Showing N matching items"` when search/filter criteria change.

---

## Part 2: Application-Wide UI Consistency Checklist

> Directly supports **WCAG 3.2.3 (Consistent Navigation)** and **WCAG 3.2.4 (Consistent Identification)** while eliminating visual and behavioral drift across entry points and modules.

### 2.1 Unify the Four Application Chrome Shells (`/`, `/portal`, `/code`, `/app`)

Currently, the four HTML entry points render inconsistent headers, banners, widths, and auth controls:

| Feature | `/` (`home.jsx`) | `/portal` (`portal.jsx`) | `/code` (`code.jsx`) | `/app` (`CoreShell.jsx`) |
| --- | --- | --- | --- | --- |
| `<DemoBanner>` | Yes | **Missing** | **Missing** | Yes |
| `<UrgentAlertBanner>` | Yes | Yes | Yes | **Missing** |
| Logo Height | `52px` | `56px` | `56px` | `64px` |
| Skip Link Casing | `Skip to main content` | `Skip To Main Content` | `Skip to main content` | `Skip to main content` |
| Signed-Out Actions | `Sign In` (modal) + `Create Account` (modal) | `Sign In` (`href="/"`) + `Register` (`href="/?register=1"`) | `Permits Portal` + `Sign In` (`href="/"`) | Redirects to `/` |
| Signed-In Actions | `user (Role)` + `ActionGavel` + `Go to Workspace` + `Sign out` | `Signed in as user` + `ActionGavel` + `My Permits` (**no Sign out / Workspace**) | **Ignores session (`Sign In` always shown!)** | `user (Role)` + `ActionGavel` + `Help` + `My Account` + `Change Password` + `Sign out` |
| Max Content Width | `1180px` | `1040px` | `1440px` | `1200px` (+ `252px` sidebar) |
| Floating AI (`PublicAiAssistant`) | Yes | **Missing** | **Missing** | `AiAssistantBar` (staff only) |

- [ ] **Create a single shared `<GlobalTopBar />` component in `web/src/core/PublicChrome.jsx`**
  - Render `<DemoBanner>` and `<UrgentAlertBanner>` consistently across `/`, `/portal`, `/code`, and `/app` (for resident view).
  - Standardize skip link text (`Skip to main content`), brand logo height (`44px`–`48px` desktop, `36px` mobile), and container width tokens (`--cd-container-max: 1200px`, `--cd-reader-max: 1440px` for 2-column code/workspace views).
  - Fetch `/api/me` on `/code` (`web/src/code.jsx`) and mount `<AuthModal>` on both `/portal` and `/code` so clicking **Sign In** or **Create Account** opens the same modal in-place (preserving `nextUrl={location.pathname + location.search}`) instead of dumping the user back to `/`.
  - Standardize terminology everywhere: use **`Sign In`**, **`Create Account`** (not `"Register"` on `/portal`), **`Sign Out`** (consistent casing), and **`Workspace`** (or **`My Account`** for applicants).

### 2.2 Consolidate Dual Permits Views (`/permits` vs `/portal`) and Dual Code Views (`/codification` vs `/code`)

- [ ] **Eliminate feature divergence between `/permits` (`PermitsPublicTab`) and `/portal` (`portal.jsx`)**
  - Currently, `/permits` on `home.jsx` displays permit types as a **card grid** with **no Permit Status Lookup**, whereas `/portal` displays the same catalog as a **4-column table** with custom Prev/Next pagination **plus** `<PermitLookupCard />`.
  - **Implementation Detail:** Extract `<PermitLookupCard />` into `web/src/modules/permits/` and include it in `PermitsPublicTab` (or unify both views into one shared `<PermitsStorefrontView />` supporting Cards/Table toggle + Status Lookup + `<Pagination />`), so `/portal` and `/permits` offer identical capabilities and design.

### 2.3 Standardize Modals (`<ModalDialog>` vs Native `<dialog>`)

- [ ] **Unify all 28 dialogs onto `<ModalDialog>` (or a single accessible `<Modal>` wrapper) using `.modal-backdrop` and `.modal-card`**
  - **Current Split:** 18 modals use `<ModalDialog>` (with inline styles using inconsistent `zIndex: 120`, `1000`, or `1100` instead of `.modal-backdrop` in `app.css:1177`), while 10 modals use raw native `<dialog>` (`CoreShell.jsx:1151`, `AuthModal.jsx:163`, `LiveVotingBoardModal.jsx:65`, `PdfAccessibilityPage.jsx:883,921`, `PdfComplianceButton.jsx:76`, `RequestAccessibleVersionButton.jsx:94`, `AgendaQuickGuideModal.jsx:31`, `BacklogPage.jsx:108`, `ImportAgendaDialog.jsx:84`), which inherits `max-width: 360px` from `app.css:404`, lacks consistent backdrop-click dismissal, and has inconsistent header/close button placement.
  - **Implementation Detail:**
    - Standardize `<ModalDialog>` to apply `className="modal-backdrop"` (`z-index: 1050`; `ConfirmDialog` at `z-index: 1100`) and render a standard `.modal-card` header (`<div className="between"><h2 id={titleId}>...</h2><button type="button" className="btn sm" aria-label="Close dialog">✕</button></div>`), scrollable body (`max-height: 85vh; overflow-y: auto`), and right-aligned `.dialog-actions` footer (`Cancel` on left, primary CTA on right).
    - Migrate the 10 native `<dialog>` components to `<ModalDialog>` with standardized size variants (`sm: 420px`, `md: 640px`, `lg: 960px`).

### 2.4 Fix Undefined Badge Variants & Standardize Semantic `<StatusBadge />`

- [ ] **Define missing CSS badge classes, remove duplicate CSS rules, and create a shared `<StatusBadge />` in `web/src/core/`**
  - **CSS Bugs Found in `web/app.css` & JSX:**
    1. `.badge.final` is used in **5 places** (`CivicRecordsPublicTabs.jsx:593`, `AgendaDetailPage.jsx:95`, `FieldInspectorPage.jsx:517, 695`, `RenewalsPage.jsx:178`) and `.badge.review` is used in **2 places** (`PermitDetailWorkspace.jsx:622`, `UtilityBillingWorkspace.jsx:540`), **neither of which exists in `web/app.css`**—causing `"passed"`, `"online"`, `"paid"`, and `"under_review"` statuses to render as plain gray!
    2. `.badge.draft` is defined **twice** in `web/app.css` (line 262 `#fffbeb` and line 270 `#fef3c7`) and is misused in 30+ places as a generic pill for blog categories, search result module labels (`PublicHomeWidgets.jsx:160`), file attachment chips (`CouncilPage.jsx:242`), item counts (`PermitCatalogAdminPage.jsx:489`), and **all permit lookup statuses** in `portal.jsx:260` (even issued/approved permits!).
    3. `.empty-state` is defined **twice** in `web/app.css` (line 327 and line 1168) with conflicting padding and `border-radius`.
  - **Implementation Detail:**
    - Add `.badge.neutral` (slate `#f1f5f9` / `#334155` / border `#cbd5e1`) for non-status metadata tags (categories, counts, module names), `.badge.final` (alias to `.badge.ok` green), and `.badge.review` (alias to `.badge.info` blue); deduplicate `.badge.draft` and `.empty-state` in `web/app.css`.
    - Promote `web/src/modules/complaints/constants.jsx`'s `StatusBadge` into a shared `web/src/core/StatusBadge.jsx` mapping canonical domain statuses (`approved`/`paid`/`passed`/`active`/`published`/`fulfilled` → `ok`; `under_review`/`scheduled`/`open`/`speaking` → `info`; `pending`/`draft`/`partial`/`waived` → `warn`; `denied`/`failed`/`overdue`/`unpaid`/`disabled` → `danger`) with human-readable formatting (`under_review` → `Under Review`, never raw snake_case).

### 2.5 Standardize Navigation Breadcrumbs, Skeletons, Empty States, Tables & Forms

- [ ] **Adopt `.page-breadcrumb` across all detail & nested views**
  - **Issue:** `.page-breadcrumb` is styled in `web/app.css:296–326` with **0 usages** in JSX; views instead mix `<a href="/">← All Public Services</a>`, `<button className="btn sm">← Back to Queue</button>`, and `.link-btn` links.
  - **Implementation Detail:** Create `<Breadcrumb items={[{ label, href, onClick }, ...]} />` in `web/src/core/` using `<nav aria-label="Breadcrumb"><ol className="page-breadcrumb-trail">...</ol></nav>` and use it consistently on public sub-views (`Home / Permits & Fees`, `Home / Blog / Post Title`) and `/app` workspaces (`Permits Review / PRM-2026-0014`, `Agendas / Regular Council Meeting`).

- [ ] **Adopt `<LoadingSkeleton />` and `<EmptyState />` across all modules**
  - **Issue:** `.skeleton` (`app.css:1126`) is used only in `home.jsx`; `.empty-state` (`app.css:1168`) is used in only 3 of 134 files.
  - **Implementation Detail:** Create `<LoadingSkeleton variant="cards|table|detail" label="Loading…" />` (always wrapping with `role="status"` + `.sr-only` label) and `<EmptyState icon={...} title="..." description="..." action={...} />`, replacing ad-hoc `<p className="muted">Loading...</p>` and bare `"No items found"` paragraphs across public and staff tabs.

- [ ] **Migrate `portal.jsx` custom pagination to `<Pagination />`**
  - **File:** `web/src/portal.jsx` (lines 145–151, 193–199).
  - **Implementation Detail:** Replace the standalone `Rows Per Page` `<select>` and custom Prev/Next buttons with `usePagination` + `<Pagination />` from `web/src/core/Pagination.jsx` so every paginated table in DocketHall shares `"Showing X–Y of Z"`, row-count selector placement, and keyboard behavior.

- [ ] **Remove redundant `<tr onClick>` / `<div onClick>` wrappers where inner buttons exist**
  - **Files:** `ComplaintLogPage.jsx:125`, `ComplaintsManagePage.jsx:417`, `PropertyProfilePage.jsx:663`, `RecordsPage.jsx:582`, `FieldInspectorPage.jsx:632, 675`, `CalendarPublicTab.jsx:195`.
  - **Implementation Detail:** Either use the `.stretched-card-trigger` CSS pattern (`app.css:178`) on the primary `<button>` inside cards so the whole card is clickable *without* attaching non-semantic `<div onClick>` handlers, or keep table row selection strictly on the primary ID `.link-btn` / explicit `Open` button so clicking text to copy a street address or parcel ID in a table row does not unexpectedly navigate away.

---

## Part 3: Modern Civic Storefront UX Evaluation & Civic Storefront Blueprint

### 3.1 Why a Modern Storefront Is a Strong UX Model for DocketHall

modern storefront excels at turning a diverse catalog of hardware, subscriptions, accessories, and support workflows into an effortless self-service journey:

| Storefront Pattern | DocketHall "Shopping for City Services" Equivalent |
| --- | --- |
| Sticky minimalist top bar with category links + right utility icons | Persistent civic header across `/`, `/portal`, `/code`, `/app` with top service categories + Search, Ask AI, My Docket, 9-Dots Launcher, Account |
| Expandable top-bar Search omnibox | Instant `/api/public/search` omnibox reachable from *every* page (not only `/` overview) |
| Shopping Cart / Bag with item badge | **"My Docket" Drawer** (unpaid utility bills/citations/fees, draft permit applications, pending action items) |
| **9-Dots Apps Launcher** | **9-Dots "City Services & Apps" Launcher** (instant 3×3 module switcher + Staff Workspace + external municipal ecosystem links) |
| Avatar Account Popover (`Orders, Devices, Repairs, Subscriptions, Settings`) | Unified Account Popover (`My Account, My Permits, My Bills, My Complaints, Switch to Staff Workspace, Change Password, Sign Out`) |
| Spacious Hero with 1–2 high-contrast pill CTAs | Clean City Welcome Hero with omnibox search + popular resident action pills (`Apply for a Permit`, `Pay a Bill`, `Report 311 Issue`) |
| Always-visible Category Ribbon & Filter Chips | Visual category strip + instant filter chips showing **all** enabled city services without hiding 11+ modules behind `"Show All (15)"` |
| Product Cards with upfront price, swatches & key specs | Civic Service & Permit Cards with upfront **Fee**, **Avg Turnaround (SLA)**, **Account Required / Anonymous**, and **Required Docs** pills |
| *"Help Me Choose"* & *"Compare Models"* matrix | Public pre-login **"Find the Right Permit / Service"** wizard + side-by-side **Facility Rental / Permit Comparison Matrix** |
| Sticky Sub-Nav / Sticky Purchase Bar on long scroll pages | Sticky contextual action bar on `PermitApplyPage`, `PermitDetailWorkspace`, `AgendaDetailPage`, and `CodeLibraryViewer` |
| Multi-column "Doormat" Sitemap Footer | Structured 4-column municipal footer (`Permits & Services`, `Meetings & Code`, `Pay & Report`, `City Hall & Accessibility`) |

---

### 3.2 Dedicated Evaluation: Should DocketHall Have a "9-Dots" App Launcher Menu?

**Verdict: Yes — as a global top-right cross-module & civic-ecosystem switcher, paired with visible on-page navigation.**

#### Why It Makes Sense
1. **Solves DocketHall's Cross-Portal Trap:** Right now, if a resident or clerk is reading an ordinance on `/code`, checking permits on `/portal`, reviewing an agenda on `/agendas`, or working inside `/app/my-permits`, there is **no global module switcher** in the top header. A 9-dots waffle button in the top-right utility bar provides universal, 1-click navigation to any city service or workspace tool from *any* URL without cluttering the header.
2. **Bridges Public Modules, Resident Self-Service, and Staff Tools:** Just as a modern 9-dots app launcher groups core apps at the top and Workspace/admin tools below a divider, DocketHall's launcher can dynamically adapt to `/api/modules/public` and `/api/me`:
   - **Section 1 — City Services (Public 3×3 Grid using `<ServiceIcon badge />`):** *Permits*, *Pay Bills*, *Agendas*, *City Code*, *311 / Complaints*, *Calendar & Rentals*, *Public Records*, *Directory*, *Blog & News* (plus any remaining enabled public modules).
   - **Section 2 — My Workspace (Shown when signed in, or quick shortcuts):** *My Account*, *My Permits*, *Action Items*, and—for staff/admins—*Staff Workspace (`/app`)*, *Field Inspector*, *Live Meeting*, *Admin Settings*.
   - **Section 3 — Municipal Ecosystem Links (Optional tenant config in `GeneralPrefsPage`):** External links to *Main City Website*, *GIS Parcel Map*, *Public Library*, *Parks & Rec*, or *Municipal Court*, making DocketHall feel seamlessly integrated with the rest of the city's web presence.

#### UX Guardrail (Critical for Municipal Audiences)
- **Never rely on the 9-dots icon as the *sole* navigation on the homepage.** Unlike daily Gmail users, infrequent municipal visitors (including older adults) may not recognize an unlabeled 3×3 dot grid at first glance. Keep top-level category links in the header (on desktop) and keep the full visual City Services grid on `/`, using the 9-dots launcher as the **omnipresent quick-switcher** across all pages (and consider an optional subtle tooltip / hover label `"Apps"` or `"Services"`).

#### Checklist to Implement `<CivicAppLauncher />` (9-Dots Menu)
- [ ] **Create `web/src/core/CivicAppLauncher.jsx` and mount in `<GlobalTopBar />` (`/`, `/portal`, `/code`, `/app`)**
  - Render a `40×40px` (`border-radius: 999px` hover circle, modern storefront style) trigger button with a clean `3×3` SVG grid icon (`aria-hidden="true"`), `aria-label="City services and apps"`, `aria-haspopup="dialog"`, `aria-expanded={open}`, and `aria-controls={panelId}`.
  - Open a rounded elevated popover (`width: min(360px, calc(100vw - 1.5rem))`, `max-height: min(520px, calc(100vh - 5rem))`, `overflow-y: auto`, `border-radius: 16px`, `box-shadow: 0 14px 36px rgba(15,23,42,.18)`).
  - Lay out tiles in a `3-column` CSS grid (`grid-template-columns: repeat(3, minmax(0, 1fr))`), each tile rendering `<ServiceIcon id={item.id} size={22} badge />` stacked above a crisp 1–2 word label (`Permits`, `Pay Bills`, `Agendas`, `City Code`, `Report 311`, `Calendar`, `Records`, `Directory`, `News`).
  - Highlight the currently active module tile with `aria-current="page"` and `background: var(--cd-tint)`.
  - Implement full **WCAG 2.1 keyboard support**: `attachDialogA11y` (or arrow-key 2D grid navigation + `Tab`), `Escape` closes and restores focus to the 9-dots button, outside pointer click closes, and closed state unmounts from the DOM so off-screen links never receive `Tab` focus.
  - Optional admin enhancement in `GeneralPrefsPage.jsx` (`Homepage` or `Identity` tab): allow cities to configure external "Civic Ecosystem Launcher Links" (label + URL + icon) rendered in the bottom section of the 9-dots popover.

---

### 3.3 modern storefront Interface Enhancements Checklist for DocketHall

- [ ] **1. Sticky Minimalist Global Header with Category Nav & Right Utility Bar**
  - **Files:** `web/src/core/PublicChrome.jsx`, `web/src/core/CoreShell.jsx`, `web/app.css`.
  - **Details:**
    - Make `<header>` sticky (`position: sticky; top: 0; z-index: 80; background: rgba(255,255,255,0.95); backdrop-filter: blur(8px)`—respecting custom dark header themes via `--cd-header-bg`).
    - **Left:** City Logo + City Name.
    - **Center (Public views ≥ 960px):** `<nav aria-label="Primary categories">` with 5 clean top-level links (`Permits`, `Pay & Report`, `Meetings & Code`, `Calendar & Rentals`, `City Info`) with active underline indicator; collapse cleanly into a focus-trapped mobile drawer on `< 960px`.
    - **Right Utility Cluster (Universal across `/`, `/portal`, `/code`, `/app`):**
      1. **Global Search Trigger (`🔍`)**: Expands an inline/overlay omnibox running `/api/public/search` from *any* page (`role="search"`), with `Escape` to collapse.
      2. **Help / Ask City Hall (`?` / `✨`)**: Quick access to Help Docs or `PublicAiAssistant`.
      3. **"My Docket" / Action Gavel (`ActionGavel`)**: For staff, shows pending workflow items; **extend for signed-in residents** (and anonymous local-session lookups) to show unpaid bills in cart, draft permit applications, and open requests—acting like modern storefront shopping bag!
      4. **9-Dots `<CivicAppLauncher />`**.
      5. **Account Avatar Menu (`<AccountMenu />`)**: Replace the 4–5 loose header buttons (`username (Role)`, `My Account`, `Change Password`, `Sign out`) with a clean pill/avatar button (showing user initials or `"Sign In"` pill when logged out) that opens a modern popover-style account card (`Signed in as Name · Role`, `My Account`, `Switch to Staff Workspace` / `View Public Storefront`, `Change Password`, `Sign Out`).

- [ ] **2. Always-Visible Storefront Services Grid & Category Filter Chips (Remove 4-Card Truncation)**
  - **File:** `web/src/home.jsx` (lines 219–227, 403–406, 815–900), `web/app.css`.
  - **Issue:** Currently `overviewTabs` slices `visibleTabs.slice(0, 4)` by default, hiding up to 11 city services (including *Pay Utility Bill*, *Calendar & Reservations*, *Forms*, *Directory*, *Notices*) behind `"Show All City Services (15) ▾"`, and **hides the category filter pills (`SERVICE_CATEGORIES`) until expanded**!
  - **Details:**
    - Show all enabled services by default on `/`, with the **`SERVICE_CATEGORIES` horizontal filter chip bar** (`All Services`, `Permits & Reservations`, `Meetings & Code`, `Pay & Report`, `City Info`) always visible right above the grid.
    - Style active filter chips like modern storefront Material filter chips: pill shape, leading checkmark `✓` when `aria-pressed="true"`, high-contrast fill/border (`≥ 3:1`), and a live result count announcement.

- [ ] **3. Merchandising-Grade Civic "Product Cards" (Upfront Fees, Turnaround & Requirements)**
  - **Files:** `web/src/home.jsx` (service tiles), `web/src/public/CivicRecordsPublicTabs.jsx` (`PermitsPublicTab` cards, lines 122–163), `web/src/public/CalendarPublicTab.jsx` (facility rental cards), `web/src/public/ProgramsPublicSection.jsx`.
  - **Details:**
    - Adopt modern storefront spacious card hierarchy (`background: #f8fafc` or `#ffffff`, `border-radius: 16px`, generous `1.35rem` padding, subtle hover elevation, ≥ 3:1 border contrast):
      1. **Category Eyebrow / Icon Badge** (e.g., `<ServiceIcon badge />` + category pill using `.badge.neutral`).
      2. **Clear Service Title (`<h3>`)** + 2-line plain-language summary.
      3. **Structured Spec Row (modern storefront "From $X" equivalent):**
         - **Cost:** `Free` / `From $50` / `Fee Schedule`
         - **Est. Turnaround:** e.g., `Instant` or `~4 days avg` (can pull from `/api/public/transparency` permit turnaround averages!)
         - **Access:** `No login required` vs `Account required`
         - **Required Docs:** `Plans`, `Survey`, `COI` chips on permit cards (currently shown on `/portal` table line 174, **missing** on `/permits` cards in `PermitsPublicTab`!).
      4. **High-Contrast Pill CTA (`Apply`, `Reserve`, `Pay Now`, `Explore`)**.

- [ ] **4. Public Pre-Login "Help Me Choose" & Side-by-Side Comparison Modules**
  - **Files:** `web/src/public/CivicRecordsPublicTabs.jsx` (`PermitsPublicTab`), `web/src/modules/permits/PermitApplyPage.jsx` (lines 310–430), `web/src/public/CalendarPublicTab.jsx`, `web/src/public/ComplaintsPublicTab.jsx`.
  - **Details:**
    - **Extract "What Are You Trying to Do?" into a shared `<PermitFinderWidget />`** and render it at the top of public `/permits` (`/portal`) *before* authentication—so residents can type *"6-foot cedar fence"* or click *"Build or remodel on my property"*, see the matched permit, fee, and document checklist immediately, and click **Start Application** with `type` and `use` pre-selected!
    - **Add Side-by-Side Facility Comparison Matrix on `/calendar` (`CalendarPublicTab`):** Let residents compare municipal rental facilities (pavilions, community rooms, athletic fields) in a clean modern storefront comparison table/cards showing **Capacity**, **Hourly Rate**, **Full-Day Rate**, **Availability Today/Selected Date**, and **Reserve** CTA (currently facility details are hidden inside `<select>` `<option>` text on line 314!).
    - **Add Quick Decision Callout on `/complaints` (`ComplaintsPublicTab`):** Clarify **311 Service Request / Work Order** (pothole, streetlight, park maintenance) vs. **Formal Ordinance / Property Code Complaint** side-by-side at the top of the tab.

- [ ] **5. Sticky Contextual Sub-Navigation & Sticky Action / Checkout Bar**
  - **Files:** `web/src/modules/permits/PermitApplyPage.jsx`, `web/src/modules/permits/PermitDetailWorkspace.jsx`, `web/src/modules/agendas/AgendaDetailPage.jsx`, `web/src/modules/codification/CodeLibraryViewer.jsx`, `web/app.css`.
  - **Details:**
    - On long forms and multi-section detail pages, add a slim sticky sub-bar (`position: sticky; top: 3.75rem; z-index: 40`, or mobile sticky bottom bar with `scroll-padding-bottom` already supported in `app.css:28`) showing:
      - Current item title / step indicator + calculated fee or balance due.
      - Section jump links or primary action buttons (`Save Draft`, `Submit Application`, `Pay Balance`).
    - Ensure `scroll-padding-top` and `scroll-padding-bottom` account for sticky bars so focused elements are never obscured (**WCAG 2.4.7 / 2.4.11**).

- [ ] **6. Multi-Column "Doormat" Sitemap Footer**
  - **File:** `web/src/core/PublicChrome.jsx` (`PublicFooter`, lines 112–173).
  - **Issue:** Current footer is a single line with only `"Accessibility Statement"` and `"Visit Main City Website"`.
  - **Details:**
    - Upgrade `PublicFooter` to a responsive 4-column modern storefront doormat footer (`grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr))`) dynamically populated from enabled public modules:
      - **Column 1 — Permits & Services:** Permits & Fees, Facility Reservations, Forms & Polls, Programs.
      - **Column 2 — Meetings & Records:** Agendas & Minutes, City Code, Public Records & FOIA, Notices & Bids.
      - **Column 3 — Pay & Report:** Pay Utility Bill, Pay / Contest Citation, Report 311 / File Complaint, Track Status.
      - **Column 4 — City Hall & Support:** Directory & Contacts, Performance Dashboard (`/transparency`), Ask City Hall, Accessibility Statement (`/pages/accessibility-statement`), Main City Website.
    - Keep custom `branding.footer_text` (City Hall address/hours/phone) and `<PoweredByDocketHall />` in the bottom legal bar. This provides universal fallback navigation across `/`, `/portal`, and `/code` and strengthens **WCAG 2.4.5 Multiple Ways (AA)**.

---

## Part 4: Recommended Implementation Sequence & Verification Gates

Implement in four self-contained phases so each PR remains easy to review and regression-test:

- [ ] **Phase 1 — Design Tokens, CSS Cleanup & Shared Primitives (`web/app.css`, `web/src/core/`)**
  - Fix undefined `.badge.final` / `.badge.review`, add `.badge.neutral`, deduplicate `.badge.draft` and `.empty-state`, upgrade interactive card border token (`--cd-border-interactive` ≥ 3:1), and increase touch `.btn.sm` target height.
  - Build shared `<StatusBadge />`, `<Breadcrumb />`, `<LoadingSkeleton />`, `<EmptyState />`, and standardize `<ModalDialog>` (+ migrate the 10 native `<dialog>` components).

- [ ] **Phase 2 — Full WCAG 2.1 Level A & AA Remediation Across Public & Staff Views**
  - Fix heading hierarchy (`h1` → `h2` → `h3`) across all public tabs, `CodeLibraryViewer` embedded mode, and `/app` secondary tabs.
  - Remove duplicate `<GlobalSearchBar>` on `home.jsx:616`, fix redundant blog thumbnail `alt` attributes, add non-color prefixes to `CalendarPublicTab` event chips, fix `320px` reflow on `LiveVotingBoardModal`, add Pause/Resume auto-update toggle to `LiveVotingBoardModal`, add visible `<label>` tags and required-field legends, add `aria-controls` on `CoreShell` submenus, and add `role="status"` to all loading states & filter counts.

- [ ] **Phase 3 — Unified Global Header, `<AccountMenu />`, `<CivicAppLauncher />` (9-Dots) & Doormat Footer**
  - Unify `/`, `/portal`, `/code`, and `/app` top chrome with `<GlobalTopBar />`, sticky category bar, expandable header search omnibox, resident-enabled "My Docket" drawer (`ActionGavel`), 9-dots `<CivicAppLauncher />`, `<AccountMenu />` avatar popover, and 4-column `<PublicFooter />`.
  - Unify `/permits` and `/portal` catalog + `<PermitLookupCard />` + `<Pagination />`, and wire `/api/me` + `<AuthModal />` onto `/portal` and `/code`.

- [ ] **Phase 4 — Storefront Merchandising, Pre-Login "Help Me Choose", Comparison Tables & Sticky Bars**
  - Show all enabled services on `/` with always-visible Material-style category filter chips.
  - Upgrade service/permit cards with upfront Fee, Turnaround, Login-Requirement, and Required-Docs spec pills.
  - Add public `<PermitFinderWidget />` on `/permits`, Facility Comparison Matrix on `/calendar`, 311 vs. Code Complaint guide on `/complaints`, and sticky contextual action bars on long detail/application pages.

### Required Verification Before Completing Any Implementation Phase
- [ ] **Frontend Unit, Static Invariant & `axe-core` Suite + Production Bundle:**
  ```bash
  cd web && npm test && npm run build
  ```
  *(Extend the rules in `web/src/test/rules/` and the tests beside each component to assert: zero undefined `.badge.*` classes, zero heading-level skips in public tabs, zero native `<dialog>` tags once migrated, and full keyboard/Escape coverage for `<CivicAppLauncher />` and `<AccountMenu />`.)*
- [ ] **Backend & API Integration Suite (Docker + PostgreSQL):**
  ```bash
  ./scripts/test-docker.sh
  ```
- [ ] **Live Playwright WCAG 2.1/2.2 AA, 320px Reflow, Text-Spacing & Composited Contrast Audit:**
  ```bash
  node e2e/a11y-site-audit.mjs --url http://localhost:8080 --routes /,/agendas,/permits,/codification,/records,/complaints,/calendar,/notices,/blog,/gallery,/directory,/forms,/pages,/pay,/transparency,/portal,/code --fuzz-palettes --check-pdfs
  ```
