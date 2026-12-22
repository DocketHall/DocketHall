# DocketHall Accessibility Statement & Conformance Summary

**Application:** DocketHall Municipal Operations & Civic Portal  
**Conformance Standard:** WCAG 2.1/2.2 Level AA  
**Regulatory Alignment:** ADA Title II (28 CFR Part 35, Subpart H) Web & Mobile App Accessibility Rule  
**Last Reviewed:** December 20, 2026

---

## 1. Conformance Status

DocketHall's core application UI (Public Portal `/`, `/permits`, `/code`, and Authenticated Resident & Staff Workspace `/app`) **partially conforms to WCAG 2.1 Level AA**: it is designed for WCAG 2.1/2.2 AA and ADA Title II, and some content does not yet meet the standard. Known limitations:

- Older uploaded PDFs, scanned documents and Word files may have no text, structure or image descriptions.
- Captions for externally hosted video depend on the city's review; audio description is not provided by the application.
- The fixes from the December 2026 internal review have not been verified with screen readers or on physical devices. It has not yet completed an independent third-party VPAT 2.5 / Accessibility Conformance Report (ACR) audit.

### Key Accessibility Measures Built Into DocketHall
- **Keyboard-First Navigation:** Skip links (`Skip to main content`), arrow-key `role="tablist"` navigation on tabbed pages (`ArrowLeft`, `ArrowRight`, `Home`, `End`), focus-trapped modals/drawers with `Escape` dismissal and trigger focus restoration, and keyboard-scrollable data tables (`role="region" tabIndex={0}`).
- **Session Timing Control (WCAG 2.2.1):** Authenticated users receive an accessible pre-expiry alert banner before session expiration with a single-click/keyboard **Stay Signed In** extension so unsaved work is preserved.
- **Reflow & Zoom (WCAG 1.4.4 / 1.4.10):** Responsive layouts tested at 320px CSS width / 400% zoom with zero horizontal page-level overflow and unclipped form controls.
- **Color Contrast & Motion (WCAG 1.4.3 / 1.4.11):** Default theme and built-in presets are unit-tested against WCAG 2.2 AA contrast thresholds; `GeneralPrefsPage` displays live WCAG 2.1 AA contrast warnings for custom municipal colors; `prefers-reduced-motion` and `forced-colors: active` are respected in CSS and JS.
- **Form Semantics & Live Regions (WCAG 1.3.5 / 3.3.1 / 4.1.2 / 4.1.3):** Explicit `<label>` associations, `autoComplete` tokens on personal-data inputs, `aria-invalid` + `aria-describedby` error linkage, assertive error alerts (`role="alert"`), and polite status announcements (`role="status"`).
- **Automated Regression Guards:** CI and pre-commit hooks run `eslint`, `tsc --noEmit`, `vitest`, static WCAG invariant checks (`web/src/core/__tests__/a11y.test.jsx`), and `axe-core` WCAG 2.1/2.2 AA audits (`web/src/core/__tests__/axeAudit.test.jsx`).
- **Built-in PDF Accessibility Tooling:** Platform-generated PDFs use tagged WeasyPrint PDF/UA-1 output (including inline XLSX/PPTX attachments and representative `veraPDF --flavour ua1` validation samples in CI). A **strict-by-default publish gate** blocks untagged or failing PDF uploads unless remediated, paired with an approved Accessible HTML companion, justified `archived_exempt`, or given an audited admin override reason. `/app/pdf-accessibility` lets municipal staff audit PDFs, manage companions, triage archived documents, and track remediation requests.

### Known Limitations
- **Third-Party Uploaded PDFs:** Externally produced PDFs merged into packets or uploaded directly do not automatically become PDF/UA-1; they rely on upstream accessible exports or approved Accessible HTML companions.
- **Third-Party Embeds & External Services:** Optional payment portals, maps, and external video platforms are governed by their respective providers' accessibility statements.
- **Independent Audit Pending:** Automated tests and internal checks do not replace an independent third-party assistive-technology audit and VPAT 2.5 (ACR).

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
