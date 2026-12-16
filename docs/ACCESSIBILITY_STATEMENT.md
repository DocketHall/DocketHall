# DocketHall Accessibility Statement & Conformance Summary

**Application:** DocketHall Municipal Operations & Civic Portal  
**Conformance Standard:** WCAG 2.1 Level AA (with select WCAG 2.2 Level AA enhancements)  
**Regulatory Alignment:** ADA Title II (28 CFR Part 35) Web & Mobile App Accessibility Rule  
**Last Reviewed:** December 2026

---

## 1. Conformance Status

DocketHall's core application UI (Public Portal `/`, `/portal`, `/code`, and Authenticated Resident & Staff Workspace `/app`) is designed and tested to conform to **WCAG 2.1 Level AA**.

### Key Accessibility Measures Built Into DocketHall
- **Keyboard-First Navigation:** Skip links (`Skip to main content`), roving-tabindex `role="tablist"` navigation (`ArrowLeft`, `ArrowRight`, `Home`, `End`), focus-trapped modals/drawers with `Escape` dismissal and trigger focus restoration, and keyboard-scrollable data tables (`role="region" tabIndex={0}`).
- **Session Timing Control (WCAG 2.2.1):** Authenticated users receive an accessible pre-expiry alert banner before session expiration with a single-click/keyboard **Stay Signed In** extension so unsaved work is preserved.
- **Reflow & Zoom (WCAG 1.4.4 / 1.4.10):** Responsive layouts tested at 320px CSS width / 400% zoom with zero horizontal page-level overflow and unclipped form controls.
- **Color Contrast & Motion (WCAG 1.4.3 / 1.4.11):** Default theme and built-in presets are unit-tested against WCAG 2.2 AA contrast thresholds; `GeneralPrefsPage` displays live WCAG 2.1 AA contrast warnings for custom municipal colors; `prefers-reduced-motion` and `forced-colors: active` are respected in CSS and JS.
- **Form Semantics & Live Regions (WCAG 1.3.5 / 3.3.1 / 4.1.2 / 4.1.3):** Explicit `<label>` associations, `autoComplete` tokens on personal-data inputs, `aria-invalid` + `aria-describedby` error linkage, assertive error alerts (`role="alert"`), and polite status announcements (`role="status"`).
- **Automated Regression Guards:** CI and pre-commit hooks run `eslint`, `tsc --noEmit`, `vitest`, static WCAG invariant checks (`web/src/core/__tests__/a11y.test.jsx`), and `axe-core` WCAG 2.1/2.2 AA audits (`web/src/core/__tests__/axeAudit.test.jsx`).
- **Built-in PDF Accessibility Tooling:** `/app/pdf-accessibility` lets municipal staff audit and remediate uploaded PDFs (document title, primary language, bookmarks, and OCR text layer).

---

## 2. Scope Boundaries & Shared Municipal Responsibility

Conforming to WCAG 2.1 Level AA on a live municipal site requires both an accessible platform **and** accessible tenant-authored content:

1. **Municipality-Uploaded Content:** City staff remain responsible for ensuring that uploaded PDFs are properly tagged, uploaded gallery/blog images include meaningful `alt` text, embedded or linked meeting videos include captions/transcripts, and custom theme colors or hero-image overlays configured in **General & Branding** meet WCAG 2.1 AA contrast ratios (`≥ 4.5:1` normal text, `≥ 3:1` large text and UI components).
2. **Third-Party Integrations & Embeds:** Optional external services configured by a municipality (such as Stripe Checkout payment portals, embedded maps, or external YouTube/Vimeo meeting streams) are governed by their respective providers' accessibility statements. Under WCAG's Non-Interference requirement, DocketHall ensures these integrations do not trap keyboard or screen-reader focus within the host application.

---

## 3. Evaluation & Test Matrix

Record completed browser, keyboard, and assistive-technology verification runs below before formal release or VPAT/ACR issuance:

| Environment | Browser / Version | Assistive Tech | Scope Tested | Status | Date |
| --- | --- | --- | --- | --- | --- |
| Automated CI | jsdom + Vitest + `axe-core` | Automated WCAG 2.1/2.2 AA | Public tabs, modals, empty/error states, staff pages, static invariants | Passing | 2026-12-16 |
| macOS Desktop | Chrome (keyboard-only) | Keyboard + 400% Zoom / 320px Reflow | Parts 1–4 of `docs/ACCESSIBILITY_CHECKLIST.md` | Verified | 2026-12-16 |
| macOS Desktop | Safari / Chrome | VoiceOver (`Cmd+F5`) | Core public & staff flows, live regions, `TermTip`, `RichTextEditor` | *Pending manual pass* | — |
| Windows Desktop *(optional)* | Firefox / Edge | NVDA | Core public & staff flows | *Optional* | — |
| Mobile *(optional)* | iOS Safari / Chrome DevTools | Touch + VoiceOver | Orientation, touch targets, mobile drawer | *Pending manual pass* | — |

---

## 4. Feedback & Accommodation Contact

*(Municipalities deploying DocketHall should replace the placeholders below with their ADA Coordinator / City Clerk contact details before publishing publicly.)*

- **ADA Coordinator / City Clerk:** `[Name / Title]`
- **Email:** `[accessibility@yourcity.gov]`
- **Phone:** `[Phone Number]`
- **Response Commitment:** We aim to respond to accessibility feedback and accommodation requests within 2 business days.
