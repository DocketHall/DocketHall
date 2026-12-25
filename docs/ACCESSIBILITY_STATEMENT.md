# DocketHall Accessibility Statement & Conformance Summary

**Application:** DocketHall Municipal Operations & Civic Portal  
**Conformance Standard:** WCAG 2.1/2.2 Level AA  
**Regulatory Alignment:** ADA Title II (28 CFR Part 35, Subpart H) Web & Mobile App Accessibility Rule  
**Last Reviewed:** December 24, 2026

---

## 1. Conformance Status

DocketHall's core application UI (Public Portal `/`, `/permits`, `/code`, and Authenticated Resident & Staff Workspace `/app`) **partially conforms to WCAG 2.1 Level AA**: it is designed for WCAG 2.1/2.2 AA and ADA Title II, and some content does not yet meet the standard. Known limitations:

- Older uploaded PDFs, scanned documents and Word files may have no text, structure or image descriptions.
- Captions for externally hosted video depend on the city's review; audio description is not provided by the application.
- DocketHall has not completed an independent third-party audit or a VPAT 2.5 / Accessibility Conformance Report (ACR). It has not been tested with Windows screen readers or on physical phones.

### Key Accessibility Measures Built Into DocketHall
- **Keyboard-First Navigation:** Skip links (`Skip to main content`), arrow-key `role="tablist"` navigation on tabbed pages (`ArrowLeft`, `ArrowRight`, `Home`, `End`), focus-trapped modals/drawers with `Escape` dismissal and trigger focus restoration, and keyboard-scrollable data tables (`role="region" tabIndex={0}`).
- **Session Timing Control (WCAG 2.2.1):** Authenticated users receive an accessible pre-expiry alert banner before session expiration with a single-click/keyboard **Stay Signed In** extension so unsaved work is preserved.
- **Reflow & Zoom (WCAG 1.4.4 / 1.4.10):** Responsive layouts tested at 320px CSS width / 400% zoom with zero horizontal page-level overflow and unclipped form controls.
- **Color Contrast & Motion (WCAG 1.4.3 / 1.4.11):** Default theme and built-in presets are unit-tested against WCAG 2.2 AA contrast thresholds; `GeneralPrefsPage` displays live WCAG 2.1 AA contrast warnings for custom municipal colors; `prefers-reduced-motion` and `forced-colors: active` are respected in CSS and JS.
- **Form Semantics & Live Regions (WCAG 1.3.5 / 3.3.1 / 4.1.2 / 4.1.3):** Explicit `<label>` associations, `autoComplete` tokens on personal-data inputs, `aria-invalid` + `aria-describedby` error linkage, assertive error alerts (`role="alert"`), and polite status announcements (`role="status"`).
- **Automated Regression Guards:** CI and pre-commit hooks run `eslint`, `tsc --noEmit`, `vitest`, static WCAG invariant checks (`web/src/test/rules/`), and `axe-core` WCAG 2.1/2.2 AA checks (`web/src/core/__tests__/axeAudit.test.jsx`). After each merge, CI tests every Level A and AA criterion in a real browser; see [Test Results](#3-test-results-for-each-criterion).
- **Built-in PDF Accessibility Tooling:** Platform-generated PDFs use tagged WeasyPrint PDF/UA-1 output (including inline XLSX/PPTX attachments and a made-up sample of every kind checked with `veraPDF --flavour ua1` in CI). Files staff add to meeting packets, city notices, the city code and public records are checked. Under the **strict** publishing rule, the default, a failing file is refused unless it has an approved web version, a justified `archived_exempt` mark or an administrator's audited reason; a city can choose to accept failing files instead. Permit, complaint, contractor, property survey and records-request files get warnings for staff and are never refused. Pictures, ZIP files, proof-of-address files and parking or spot order attachments are not checked. `/app/pdf-accessibility` lets municipal staff audit PDFs, manage web versions, triage archived documents, and track remediation requests.

### Known Limitations
- **Uploaded PDFs:** A PDF that someone uploads does not become PDF/UA-1. A packet or the code book links to it and does not copy it in. It relies on an accessible export from the program that made it, or on an approved web version. DocketHall's test results do not cover it.
- **English only:** DocketHall's PDFs support English only. Text in another language is not marked as such.
- **Third-Party Embeds & External Services:** Optional payment portals, maps, and external video platforms are governed by their respective providers' accessibility statements.
- **Independent Audit Pending:** Automated tests and internal checks do not replace an independent third-party assistive-technology audit and VPAT 2.5 (ACR).

---

## 2. Scope Boundaries & Shared Municipal Responsibility

Conforming to WCAG 2.1 Level AA on a live municipal site requires both an accessible platform **and** accessible tenant-authored content:

1. **Municipality-Uploaded Content:** City staff remain responsible for ensuring that uploaded PDFs are properly tagged, uploaded gallery/blog images include meaningful `alt` text, embedded or linked meeting videos include captions/transcripts, and custom theme colors or hero-image overlays configured in **General & Branding** meet WCAG 2.1 AA contrast ratios (`≥ 4.5:1` normal text, `≥ 3:1` large text and UI components).
2. **Third-Party Integrations & Embeds:** Optional external services configured by a municipality (such as Stripe Checkout payment portals, embedded maps, or external YouTube/Vimeo meeting streams) are governed by their respective providers' accessibility statements. Under WCAG's Non-Interference requirement, DocketHall ensures these integrations do not trap keyboard or screen-reader focus within the host application.

---

## 3. Test Results for Each Criterion

Each Level A and AA criterion of WCAG 2.2 has a result here. WCAG 2.1 AA, which the ADA rule requires, has the same criteria without those marked "new in 2.2". WCAG 2.1 also has 4.1.1 Parsing, which is not counted: WCAG 2.2 removed it, and W3C now treats it as always met by HTML pages.

**How they were tested**
- **In a browser:** scripts open the public, resident, clerk, council and administrator pages, use them by keyboard and pointer, and measure what is shown.
- **With VoiceOver:** scripts press the keys and check what VoiceOver says, on macOS with Safari's engine.
- **By reading it:** an AI model, Claude Opus 5.6, judged whether words and pictures make sense. No person has checked its answers.

A criterion passes only when every page is clean and the tests caught every fault planted for it. What was tested only in part counts as not tested.

**What the tests do not show**
- They are DocketHall's own automated tests, on sample data. They are not an independent audit.
- They do not cover what a city adds, such as documents, photos, page text and colors, or outside services such as payments, maps and video.
- Windows screen readers, such as NVDA and JAWS, and physical phones were not tested.
- VoiceOver heard the status messages of residents' tasks. Those on staff pages were checked in the browser only.

Do not edit the tables by hand. `scripts/generate_a11y_evidence.py --publish` writes them, together with the results that DocketHall shows on a city's accessibility statement.

<!-- test results: written by scripts/generate_a11y_evidence.py --publish -->
Tested on 2026-12-25 (UTC), at commit `0b197bd8`.

| Level A and AA criteria | Passed | Did not pass | Does not apply | Not tested | Total |
|---|---|---|---|---|---|
| WCAG 2.2 | 53 | 0 | 2 | 0 | 55 |
| WCAG 2.1 | 47 | 0 | 2 | 0 | 49 |

| Criterion | Level | Result | How it was tested | Pages and tasks | Notes |
|---|---|---|---|---|---|
| 1.1.1 Non-text Content | A | Passed | in a browser, by reading it (AI judge) | 115 |  |
| 1.2.1 Audio-only and Video-only (Prerecorded) | A | Passed | in a browser | 1 |  |
| 1.2.2 Captions (Prerecorded) | A | Passed | in a browser | 1 |  |
| 1.2.3 Audio Description or Media Alternative (Prerecorded) | A | Passed | in a browser | 1 |  |
| 1.2.4 Captions (Live) | AA | Does not apply |  |  | DocketHall does not broadcast live. A live stream on another service, such as YouTube, needs captions there. |
| 1.2.5 Audio Description (Prerecorded) | AA | Does not apply |  |  | DocketHall has no video of its own. A city's recording needs a described version when it shows something that nobody says aloud. |
| 1.3.1 Info and Relationships | A | Passed | in a browser, by reading it (AI judge) | 115 |  |
| 1.3.2 Meaningful Sequence | A | Passed | in a browser | 229 |  |
| 1.3.3 Sensory Characteristics | A | Passed | by reading it (AI judge) | 115 |  |
| 1.3.4 Orientation | AA | Passed | in a browser | 115 |  |
| 1.3.5 Identify Input Purpose | AA | Passed | in a browser | 229 |  |
| 1.4.1 Use of Color | A | Passed | in a browser | 229 |  |
| 1.4.2 Audio Control | A | Passed | in a browser | 115 |  |
| 1.4.3 Contrast (Minimum) | AA | Passed | in a browser | 229 |  |
| 1.4.4 Resize Text | AA | Passed | in a browser | 115 |  |
| 1.4.5 Images of Text | AA | Passed | by reading it (AI judge) | 115 |  |
| 1.4.10 Reflow | AA | Passed | in a browser | 115 |  |
| 1.4.11 Non-text Contrast | AA | Passed | in a browser | 115 |  |
| 1.4.12 Text Spacing | AA | Passed | in a browser | 115 |  |
| 1.4.13 Content on Hover or Focus | AA | Passed | in a browser | 114 |  |
| 2.1.1 Keyboard | A | Passed | in a browser | 116 |  |
| 2.1.2 No Keyboard Trap | A | Passed | in a browser | 115 |  |
| 2.1.4 Character Key Shortcuts | A | Passed | in a browser | 115 |  |
| 2.2.1 Timing Adjustable | A | Passed | in a browser | 1 |  |
| 2.2.2 Pause, Stop, Hide | A | Passed | in a browser | 114 |  |
| 2.3.1 Three Flashes or Below Threshold | A | Passed | in a browser | 114 |  |
| 2.4.1 Bypass Blocks | A | Passed | in a browser, with VoiceOver | 120 |  |
| 2.4.2 Page Titled | A | Passed | in a browser, by reading it (AI judge) | 117 |  |
| 2.4.3 Focus Order | A | Passed | in a browser | 230 |  |
| 2.4.4 Link Purpose (In Context) | A | Passed | by reading it (AI judge) | 115 |  |
| 2.4.5 Multiple Ways | AA | Passed | in a browser | 2 |  |
| 2.4.6 Headings and Labels | AA | Passed | by reading it (AI judge) | 115 |  |
| 2.4.7 Focus Visible | AA | Passed | in a browser | 115 |  |
| 2.4.11 Focus Not Obscured (Minimum) (new in 2.2) | AA | Passed | in a browser | 115 |  |
| 2.5.1 Pointer Gestures | A | Passed | in a browser | 114 |  |
| 2.5.2 Pointer Cancellation | A | Passed | in a browser | 114 |  |
| 2.5.3 Label in Name | A | Passed | in a browser | 229 |  |
| 2.5.4 Motion Actuation | A | Passed | in a browser | 115 |  |
| 2.5.7 Dragging Movements (new in 2.2) | AA | Passed | in a browser | 115 |  |
| 2.5.8 Target Size (Minimum) (new in 2.2) | AA | Passed | in a browser | 115 |  |
| 3.1.1 Language of Page | A | Passed | in a browser | 115 |  |
| 3.1.2 Language of Parts | AA | Passed | in a browser | 229 |  |
| 3.2.1 On Focus | A | Passed | in a browser | 115 |  |
| 3.2.2 On Input | A | Passed | in a browser | 114 |  |
| 3.2.3 Consistent Navigation | AA | Passed | in a browser | 2 |  |
| 3.2.4 Consistent Identification | AA | Passed | in a browser | 2 |  |
| 3.2.6 Consistent Help (new in 2.2) | A | Passed | in a browser | 2 |  |
| 3.3.1 Error Identification | A | Passed | in a browser | 114 |  |
| 3.3.2 Labels or Instructions | A | Passed | in a browser | 229 |  |
| 3.3.3 Error Suggestion | AA | Passed | in a browser, by reading it (AI judge) | 229 |  |
| 3.3.4 Error Prevention (Legal, Financial, Data) | AA | Passed | in a browser | 115 |  |
| 3.3.7 Redundant Entry (new in 2.2) | A | Passed | in a browser | 1 |  |
| 3.3.8 Accessible Authentication (Minimum) (new in 2.2) | AA | Passed | in a browser | 1 |  |
| 4.1.2 Name, Role, Value | A | Passed | in a browser, with VoiceOver | 240 |  |
| 4.1.3 Status Messages | AA | Passed | in a browser, with VoiceOver | 121 |  |
<!-- end of test results -->

### PDF Files That DocketHall Makes

These are the results for the PDFs DocketHall makes itself, such as agendas, bills and permits. They do not cover files that the city or anyone else uploads, or what is in them, even where DocketHall turns such a file into a PDF. DocketHall's PDFs support English only.

A criterion passes only when every way of testing it was used. Where only a script's part is done, the result is "Not tested". How each is tested is in `e2e/a11y/pdf_criteria.json`. Do not edit the tables by hand.

<!-- PDF test results: written by scripts/generate_a11y_evidence.py --pdf-samples ... --publish -->
<!-- end of PDF test results -->

---

## 4. Feedback & Accommodation Contact

*(Municipalities deploying DocketHall should replace the placeholders below with their ADA Coordinator / City Clerk contact details before publishing publicly.)*

- **ADA Coordinator / City Clerk:** `[Name / Title]`
- **Email:** `[accessibility@yourcity.gov]`
- **Phone:** `[Phone Number]`
- **Response Commitment:** We aim to respond to accessibility feedback and accommodation requests within 2 business days.
