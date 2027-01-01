# DocketHall Accessibility Statement & Conformance Summary

**Application:** DocketHall Municipal Operations & Civic Portal  
**Conformance Standard:** WCAG 2.1/2.2 Level AA  
**Regulatory Alignment:** ADA Title II (28 CFR Part 35, Subpart H) Web & Mobile App Accessibility Rule  
**Last Reviewed:** December 30, 2026

---

## 1. Conformance Status

DocketHall's core application UI (Public Portal `/`, `/permits`, `/codification` (aliased from `/code`), and Authenticated Resident & Staff Workspace `/app`) **partially conforms to WCAG 2.1 Level AA**: it is designed for WCAG 2.1/2.2 AA and ADA Title II, and some content does not yet meet the standard. Known limitations:

- Some uploaded files, such as PDFs, scans and Word, Excel and PowerPoint files, may have no text, structure or image descriptions, above all older ones.
- Captions for externally hosted video depend on the city's review; audio description is not provided by the application.
- DocketHall has not completed an independent third-party audit or a VPAT 2.5 / Accessibility Conformance Report (ACR). It has not been tested with Windows screen readers or on physical phones.

### Key Accessibility Measures Built Into DocketHall
- **Keyboard-First Navigation:** Skip links (`Skip to main content`), arrow-key `role="tablist"` navigation on tabbed pages (`ArrowLeft`, `ArrowRight`, `Home`, `End`), focus-trapped modals/drawers with `Escape` dismissal and trigger focus restoration, and keyboard-scrollable data tables (`role="region" tabIndex={0}`).
- **Session Timing Control (WCAG 2.2.1):** On the workspace pages under `/app`, a signed-in user gets an alert banner in the last five minutes of a session, with a **Stay Signed In** button that works by keyboard or pointer. Public pages show no warning. A session also has a maximum length (24 hours unless the installation sets another); when a session is about to reach that length, the banner says that the session cannot be extended.
- **Reflow & Zoom (WCAG 1.4.4 / 1.4.10):** Responsive layouts tested at 320px CSS width / 400% zoom with no sideways scrolling of the page as a whole (the tests allow 2 pixels). The 320px test does not check whether individual form controls are clipped.
- **Color Contrast & Motion (WCAG 1.4.3 / 1.4.11):** Default theme and built-in presets are unit-tested against WCAG 2.2 AA contrast thresholds; `GeneralPrefsPage` displays live WCAG 2.1 AA contrast warnings for custom municipal colors; `prefers-reduced-motion` is respected in CSS and JavaScript. `forced-colors: active` is respected in CSS only.
- **Form Semantics & Live Regions (WCAG 1.3.5 / 3.3.1 / 4.1.2 / 4.1.3):** Explicit `<label>` associations, `autoComplete` tokens on sign-in fields and on most fields where people enter their own name, email, phone or address (many fields that staff fill in about other people have none), `aria-invalid` + `aria-describedby` error linkage, assertive error alerts (`role="alert"`), and polite status announcements (`role="status"`).
- **Automated Regression Guards:** CI runs `eslint`, `tsc --noEmit` and `vitest`, which includes static WCAG invariant checks (`web/src/test/rules/`) and `axe-core` WCAG 2.1/2.2 AA checks of some screens, without color contrast (`web/src/core/__tests__/axeAudit.test.jsx`). The optional pre-commit hook runs `eslint` and `tsc`, but not `vitest`, those static checks or `axe-core`. After each merge into `main` or a release branch, CI repeats the checks made in a browser. CI does not run VoiceOver, which is run by hand, and does not ask the AI model again: it reuses the model's saved answers. For the PDFs DocketHall makes, CI runs the script checks and veraPDF, but not the keyboard, orientation or reflow tests. See [Test Results](#3-test-results-for-each-criterion).
- **Built-in PDF Accessibility Tooling:** Platform-generated PDFs use tagged WeasyPrint PDF/UA-1 output (including inline XLSX/PPTX attachments, template-generated resolutions and ordinances rendered inline inside the accessible packet PDF, and a made-up sample of every kind checked with `veraPDF --flavour ua1` in CI). PDF, Word, Excel and PowerPoint files added to meeting packets, city notices, the city code and public records are checked. Under the **strict** publishing rule, the default, a failing file is refused. An administrator can accept most such files by giving a reason, which is recorded in the audit log. An approved web version or an `archived_exempt` mark also lets the same file be uploaded again to the same notice, code section, packet or minutes. A city can choose to accept failing files instead. Under either rule, old `.doc`, `.xls` and `.ppt` files, and PDFs that are too damaged or complex to check, are refused in those places. A locked PDF cannot be checked, and counts as a failing file. When a bulk import of the city code includes a refused PDF, its text can still be imported, but the file is not attached. Permit, complaint, contractor, property survey and records-request files get warnings for staff and are never refused for accessibility. Pictures, text, CSV, ZIP, drawing and caption files, proof-of-address files and parking or spot order attachments are not checked. Neither are files on other websites that a notice or a code section links to. On `/app/pdf-accessibility`, staff check stored files, make web versions of PDFs, sort old documents and answer requests for accessible versions. What each person sees depends on their permissions.

### Known Limitations
- **Uploaded PDFs:** A PDF that someone uploads does not become PDF/UA-1. The accessible packet links to uploaded PDFs and does not copy them in, whereas template-generated resolutions and ordinances render inline inside the tagged packet PDF. The separate printable full packet (`packet-print.pdf`) merges uploaded PDFs into one file for printing and is not covered by DocketHall's PDF/UA test results. The code book prints each section's text, and links to an uploaded PDF only where a section has no text. An uploaded PDF relies on an accessible export from the program that made it, or on an approved web version. DocketHall's test results do not cover it.
- **English only:** DocketHall's PDFs support English only. Text in another language is not marked as such.
- **Third-Party Embeds & External Services:** Optional payment portals, maps, and external video platforms are governed by their respective providers' accessibility statements.
- **Independent Audit Pending:** Automated tests and internal checks do not replace an independent third-party assistive-technology audit and VPAT 2.5 (ACR).

---

## 2. Scope Boundaries & Shared Municipal Responsibility

Conforming to WCAG 2.1 Level AA on a live municipal site requires both an accessible platform **and** accessible tenant-authored content:

1. **Municipality-Uploaded Content:** City staff remain responsible for ensuring that uploaded PDFs are properly tagged, uploaded gallery/blog images include meaningful `alt` text, embedded or linked meeting videos include captions/transcripts, and custom theme colors or hero-image overlays configured in **General & Branding** meet WCAG 2.1 AA contrast ratios (`≥ 4.5:1` normal text, `≥ 3:1` large text and UI components).
2. **Third-Party Integrations & Embeds:** Optional external services configured by a municipality (such as Stripe Checkout payment portals, embedded maps, or external YouTube/Vimeo meeting streams) are governed by their respective providers' accessibility statements. DocketHall's tests do not cover these services, or whether they trap keyboard or screen-reader focus.

---

## 3. Test Results for Each Criterion

Each Level A and AA criterion of WCAG 2.2 has a result here. WCAG 2.1 AA, which the ADA rule requires, has the same criteria without those marked "new in 2.2". WCAG 2.1 also has 4.1.1 Parsing, which is not counted: WCAG 2.2 removed it, and W3C now treats it as always met by HTML pages.

**How they were tested**
- **In a browser:** scripts open the public, resident, clerk, council and administrator pages, use them by keyboard and pointer, and measure what is shown.
- **With VoiceOver:** scripts press the keys and check what VoiceOver says, on macOS with Safari's engine.
- **By reading it:** AI models (Claude Opus 5.6 and Gemini) judged whether words and pictures make sense. No person has checked their answers.

A criterion passes only when every page is clean and the tests caught every fault planted for it. What was tested only in part counts as not tested.

**What the tests do not show**
- They are DocketHall's own automated tests, on sample data. They are not an independent audit.
- They do not cover what a city adds, such as documents, photos, page text and colors, or outside services such as payments, maps and video.
- Windows screen readers, such as NVDA and JAWS, and physical phones were not tested.
- The VoiceOver tests checked the status messages of only 29 tasks. Residents' tasks were signing in, a records request, a request for an accessible version, a 311 request, a code complaint, a records search, reserving a spot, leaving a request that was not sent, and trying again when a page did not load. The others were staff and council tasks, such as reviewing a permit and saving a meeting. Other status messages were checked in the browser only.

Do not edit the tables by hand. `e2e/a11y/tools/generate_a11y_evidence.py --publish` writes them, together with the results that DocketHall shows on a city's accessibility statement.

<!-- test results: written by e2e/a11y/tools/generate_a11y_evidence.py --publish -->
Tested on 2027-01-01 (UTC), at commit `bccaddc6f`.

| Level A and AA criteria | Passed | Did not pass | Does not apply | Not tested | Total |
|---|---|---|---|---|---|
| WCAG 2.2 | 53 | 0 | 2 | 0 | 55 |
| WCAG 2.1 | 47 | 0 | 2 | 0 | 49 |

| Criterion | Level | Result | How it was tested | Pages and tasks | Notes |
|---|---|---|---|---|---|
| 1.1.1 Non-text Content | A | Passed | in a browser, by reading it (AI judge) | 136 |  |
| 1.2.1 Audio-only and Video-only (Prerecorded) | A | Passed | in a browser | 1 |  |
| 1.2.2 Captions (Prerecorded) | A | Passed | in a browser | 1 |  |
| 1.2.3 Audio Description or Media Alternative (Prerecorded) | A | Passed | in a browser | 1 |  |
| 1.2.4 Captions (Live) | AA | Does not apply |  |  | DocketHall does not broadcast live. A live stream on another service, such as YouTube, needs captions there. |
| 1.2.5 Audio Description (Prerecorded) | AA | Does not apply |  |  | DocketHall has no video of its own. A city's recording needs a described version when it shows something that nobody says aloud. |
| 1.3.1 Info and Relationships | A | Passed | in a browser, by reading it (AI judge) | 136 |  |
| 1.3.2 Meaningful Sequence | A | Passed | in a browser | 259 |  |
| 1.3.3 Sensory Characteristics | A | Passed | by reading it (AI judge) | 136 |  |
| 1.3.4 Orientation | AA | Passed | in a browser | 136 |  |
| 1.3.5 Identify Input Purpose | AA | Passed | in a browser | 259 |  |
| 1.4.1 Use of Color | A | Passed | in a browser | 259 |  |
| 1.4.2 Audio Control | A | Passed | in a browser | 136 |  |
| 1.4.3 Contrast (Minimum) | AA | Passed | in a browser | 259 |  |
| 1.4.4 Resize Text | AA | Passed | in a browser | 136 |  |
| 1.4.5 Images of Text | AA | Passed | by reading it (AI judge) | 136 |  |
| 1.4.10 Reflow | AA | Passed | in a browser | 136 |  |
| 1.4.11 Non-text Contrast | AA | Passed | in a browser | 136 |  |
| 1.4.12 Text Spacing | AA | Passed | in a browser | 136 |  |
| 1.4.13 Content on Hover or Focus | AA | Passed | in a browser | 123 |  |
| 2.1.1 Keyboard | A | Passed | in a browser | 139 |  |
| 2.1.2 No Keyboard Trap | A | Passed | in a browser | 136 |  |
| 2.1.4 Character Key Shortcuts | A | Passed | in a browser | 136 |  |
| 2.2.1 Timing Adjustable | A | Passed | in a browser | 1 |  |
| 2.2.2 Pause, Stop, Hide | A | Passed | in a browser | 123 |  |
| 2.3.1 Three Flashes or Below Threshold | A | Passed | in a browser | 123 |  |
| 2.4.1 Bypass Blocks | A | Passed | in a browser, with VoiceOver | 141 |  |
| 2.4.2 Page Titled | A | Passed | in a browser, by reading it (AI judge) | 138 |  |
| 2.4.3 Focus Order | A | Passed | in a browser | 262 |  |
| 2.4.4 Link Purpose (In Context) | A | Passed | by reading it (AI judge) | 136 |  |
| 2.4.5 Multiple Ways | AA | Passed | in a browser | 2 |  |
| 2.4.6 Headings and Labels | AA | Passed | by reading it (AI judge) | 136 |  |
| 2.4.7 Focus Visible | AA | Passed | in a browser | 136 |  |
| 2.4.11 Focus Not Obscured (Minimum) (new in 2.2) | AA | Passed | in a browser | 136 |  |
| 2.5.1 Pointer Gestures | A | Passed | in a browser | 123 |  |
| 2.5.2 Pointer Cancellation | A | Passed | in a browser | 123 |  |
| 2.5.3 Label in Name | A | Passed | in a browser | 259 |  |
| 2.5.4 Motion Actuation | A | Passed | in a browser | 136 |  |
| 2.5.7 Dragging Movements (new in 2.2) | AA | Passed | in a browser | 124 |  |
| 2.5.8 Target Size (Minimum) (new in 2.2) | AA | Passed | in a browser | 136 |  |
| 3.1.1 Language of Page | A | Passed | in a browser | 136 |  |
| 3.1.2 Language of Parts | AA | Passed | in a browser | 259 |  |
| 3.2.1 On Focus | A | Passed | in a browser | 136 |  |
| 3.2.2 On Input | A | Passed | in a browser | 123 |  |
| 3.2.3 Consistent Navigation | AA | Passed | in a browser | 2 |  |
| 3.2.4 Consistent Identification | AA | Passed | in a browser | 2 |  |
| 3.2.6 Consistent Help (new in 2.2) | A | Passed | in a browser | 2 |  |
| 3.3.1 Error Identification | A | Passed | in a browser | 124 |  |
| 3.3.2 Labels or Instructions | A | Passed | in a browser | 259 |  |
| 3.3.3 Error Suggestion | AA | Passed | in a browser, by reading it (AI judge) | 259 |  |
| 3.3.4 Error Prevention (Legal, Financial, Data) | AA | Passed | in a browser | 126 |  |
| 3.3.7 Redundant Entry (new in 2.2) | A | Passed | in a browser | 1 |  |
| 3.3.8 Accessible Authentication (Minimum) (new in 2.2) | AA | Passed | in a browser | 1 |  |
| 4.1.2 Name, Role, Value | A | Passed | in a browser, with VoiceOver | 284 |  |
| 4.1.3 Status Messages | AA | Passed | in a browser, with VoiceOver | 155 |  |
<!-- end of test results -->

### PDF Files That DocketHall Makes

These are the results for the PDFs DocketHall makes itself, such as agendas, bills and permits. They do not cover files that the city or anyone else uploads, or what is in them. How DocketHall turns an attached file into a PDF was tested only with made-up sample files. DocketHall's PDFs support English only.

Each criterion has its own list of the ways it must be tested, from one to three. It passes for a kind of PDF only when each of those ways was used on every sample of that kind and found no fault in the file. The ways are: scripts; scripts that press keys in two PDF viewers; an AI model that reads each sample's pages and tags; the same model reading a written record of what the VoiceOver screen reader said; for orientation, a test page built with PDF.js in a phone-sized window; and for reflow, a page made from each file's tags, 320 CSS px wide, which a script measures and the model compares with the PDF. No real phone was turned, and reflow was not tried in any PDF viewer. VoiceOver was used for only three criteria: 1.3.1, 1.3.2 and 4.1.2. No person checks these PDFs or the model's answers. The model's answers count only when it also caught the faults planted among the samples. How each criterion is tested is in `e2e/a11y/pdf_criteria.json`, and how to repeat it all is in [`e2e/a11y/PDF_TESTING.md`](../e2e/a11y/PDF_TESTING.md).

**How well a file is read also depends on the viewer.** VoiceOver was recorded with every sample in Preview. One sample each of 12 kinds was also recorded in Safari and in Chrome for Testing: agenda packets, agenda summaries, minutes, resolutions, the full city code, single code sections, permit summaries, permit receipts, both certificates, bill receipts and utility statements. The other samples, among them violation notices and hearing letters, were recorded in Preview only. Adobe Acrobat, Windows screen readers and PDF viewers on phones were not tested.

A result here is about the file, not the viewer. Where the file's tags were right but a viewer read them wrong, the file could still pass. In most such cases another viewer read the same part right, but not in all: no viewer said how the entries in a table of contents are nested. Most of these faults were in Chrome. In several files it did not say column or row headers with table cells, said that ordinary lines were headings, and missed lists. In the sample section of the city code it found no headings at all. Safari skipped two list items when it read the sample city code from start to end. Preview and Safari name the window after the file, not the document's title. In Safari, VoiceOver's rotor offers no list of headings or links for a PDF.

**On a Mac, to follow links in a PDF by keyboard, try Google Chrome or Firefox.** Press Tab to reach a link. In Preview and Safari, the keyboard does not reach links in a PDF; the scrolling keys still move through the file.

What was tried: scripts pressed Tab, Shift+Tab, Enter and the scrolling keys in Firefox and in Chromium's PDF viewer, which Google Chrome is built on, both in a Linux container. They did not try Google Chrome itself, or Firefox on a Mac. On a Mac, scripts found that Tab and Option+Tab moved to no link in Preview or Safari, in two of our sample files or in one DocketHall did not make, with the Mac's "Keyboard navigation" setting and Safari's "Press Tab to highlight each item on a webpage" turned on. Control+Tab, tried once on that last file, reached no link either. Apart from the scripts, a person tried one file on a Mac, an agenda packet made by an earlier version, with the Full Keyboard Access setting on: in Google Chrome, Tab reached a link in the contents and Space went to its page; in Preview, Tab highlighted each page as a whole and started over; in Safari, Tab only went round Safari's top bar. One file tried by hand does not count toward any result below.

**Matterhorn Protocol:** DocketHall's own tests also checked 43 made-up sample PDFs, covering all 20 kinds that DocketHall makes, against the 137 failure conditions of the [Matterhorn Protocol 1.1](https://pdfa.org/resource/the-matterhorn-protocol/), the PDF Association's list of ways a PDF can fail PDF/UA-1. None failed: 76 conditions passed, 59 do not apply, and the protocol gives no test for the other 2. Scripts and an AI model did the testing, not a person, although the protocol expects a person to judge some conditions. This is not a certification of PDF/UA, and it does not cover uploaded files. [All results](../e2e/a11y/matterhorn/RESULTS.md).

<!-- Do not edit the tables below by hand. -->
<!-- PDF test results: written by e2e/a11y/tools/generate_a11y_evidence.py --pdf-samples ... --publish -->
Results put together on 2026-12-30 (UTC), on made-up sample data. Scripts checked the PDFs at commit `8861af2da`. An AI model, Claude Opus 5.6 and Gemini, judged their pages and tags, and read a written record of what VoiceOver on macOS 26.6.2 (all 41 samples in Preview, and 12 of them in Safari and Chrome for Testing too) said. The model's answers, and any recording, may have been made with earlier versions of the software. They count only for samples whose words, tags and colors have not changed since, and a change in layout alone may not be noticed. No person has checked these PDFs or the model's answers.

Kinds of PDF (20): Agenda packets; Agenda summaries; Meeting minutes; Attachments that DocketHall turns into PDFs; Resolutions, ordinances, proclamations and memos; The full city code; Single sections of the city code; Permit summaries; Permit receipts and fee statements; Certificates of occupancy; Certificates of compliance; Violation notices; Hearing letters to neighbors; Bill receipts; Utility statements; Inspector permit and fee reports; Assessor permit logs; Building inspection summaries; Delinquent utility tax rolls; Form submissions.

| Level A and AA criteria | Passed | Did not pass | Does not apply | Not tested | Total |
|---|---|---|---|---|---|
| WCAG 2.1 | 21 | 0 | 29 | 0 | 50 |
| WCAG 2.2 additions | 2 | 0 | 4 | 0 | 6 |

| Criterion | Level | Result | Notes |
|---|---|---|---|
| 1.1.1 Non-text Content | A | Passed | A script found that each picture a screen reader announces has a description. An AI model read each sample and found no fault. |
| 1.2.1 Audio-only and Video-only (Prerecorded) | A | Does not apply | These PDFs have no audio or video. |
| 1.2.2 Captions (Prerecorded) | A | Does not apply | These PDFs have no audio or video. |
| 1.2.3 Audio Description or Media Alternative (Prerecorded) | A | Does not apply | These PDFs have no audio or video. |
| 1.2.4 Captions (Live) | AA | Does not apply | These PDFs have no audio or video. |
| 1.2.5 Audio Description (Prerecorded) | AA | Does not apply | These PDFs have no audio or video. |
| 1.3.1 Info and Relationships | A | Passed | A script found that the tables have marked headings. A script found no skipped heading level. An AI model read each sample and found no fault. An AI model read what VoiceOver said for each sample and found no fault. |
| 1.3.2 Meaningful Sequence | A | Passed | A script compared the order a screen reader follows with the order on the page, and found no step backward. An AI model read each sample and found no fault. An AI model read what VoiceOver said for each sample and found no fault. |
| 1.3.3 Sensory Characteristics | A | Passed | An AI model read each sample and found no fault. |
| 1.3.4 Orientation | AA | Passed | Scripts found no code, opening action, self-arranging form or 'turn your phone' wording in the files, and a test page built with PDF.js, in a phone-sized Chromium window, showed every page both ways. No real phone was turned. |
| 1.3.5 Identify Input Purpose | AA | Does not apply | These PDFs have no form fields or blanks for typing. |
| 1.4.1 Use of Color | A | Passed | An AI model read each sample and found no fault. |
| 1.4.2 Audio Control | A | Does not apply | These PDFs have no audio or video. |
| 1.4.3 Contrast (Minimum) | AA | Passed | A script measured the contrast of the text. Words inside pictures were not measured. |
| 1.4.4 Resize Text | AA | Passed | An AI model read each sample and found no fault. |
| 1.4.5 Images of Text | AA | Passed | An AI model read each sample and found no fault. |
| 1.4.10 Reflow | AA | Passed | A script made a page 320 px wide from each file's tags. It found no tagged words or pictures missing, no untagged pictures, no untagged words but page numbers, and nothing but data tables to scroll sideways. This shows the tags hold what reflow needs, not that any PDF viewer shows it: none was tried. An AI model compared that narrow page with the PDF's pages and found nothing lost that a reader needs. |
| 1.4.11 Non-text Contrast | AA | Passed | An AI model read each sample and found no fault. |
| 1.4.12 Text Spacing | AA | Does not apply | WCAG limits this criterion to content "implemented using markup languages", and W3C's guide to documents (WCAG2ICT) says it "only applies to non-web documents and software that are implemented using markup languages and allow the user to modify these text spacing properties". PDF is not a markup language, and we know of no PDF viewer setting for text spacing. |
| 1.4.13 Content on Hover or Focus | AA | Does not apply | Nothing extra appears in these PDFs when you point at something or move to it with the keyboard. |
| 2.1.1 Keyboard | A | Passed | A script pressed Tab, Shift+Tab, Enter and the scrolling keys in Chromium's PDF viewer and in Firefox, and watched the screen. On a Mac, Preview and Safari did not move the keyboard to any link in the two of these files tried, or in one DocketHall did not make. |
| 2.1.2 No Keyboard Trap | A | Passed | A script pressed Tab, Shift+Tab, Enter and the scrolling keys in Chromium's PDF viewer and in Firefox, and watched the screen. On a Mac, Preview and Safari did not move the keyboard to any link in the two of these files tried, or in one DocketHall did not make. |
| 2.1.4 Character Key Shortcuts | A | Does not apply | These PDFs have no keyboard shortcuts of their own. |
| 2.2.1 Timing Adjustable | A | Does not apply | These PDFs have no time limits. |
| 2.2.2 Pause, Stop, Hide | A | Does not apply | Nothing in these PDFs moves, blinks or updates. |
| 2.3.1 Three Flashes or Below Threshold | A | Does not apply | Nothing in these PDFs flashes. |
| 2.4.1 Bypass Blocks | A | Does not apply | This criterion is about finding your way through a set of documents. Each of these PDFs is a single file that is not part of a set. |
| 2.4.2 Page Titled | A | Passed | A script found a title on each file. An AI model read each sample and found no fault. |
| 2.4.3 Focus Order | A | Passed | A script pressed Tab, Shift+Tab, Enter and the scrolling keys in Chromium's PDF viewer and in Firefox, and watched the screen. On a Mac, Preview and Safari did not move the keyboard to any link in the two of these files tried, or in one DocketHall did not make. |
| 2.4.4 Link Purpose (In Context) | A | Passed | A script found no link that reads as a web address alone or as an unclear word, such as "here". An AI model read each sample and found no fault. |
| 2.4.5 Multiple Ways | AA | Does not apply | This criterion is about finding your way through a set of documents. Each of these PDFs is a single file that is not part of a set. |
| 2.4.6 Headings and Labels | AA | Passed | An AI model read each sample and found no fault. |
| 2.4.7 Focus Visible | AA | Passed | A script pressed Tab, Shift+Tab, Enter and the scrolling keys in Chromium's PDF viewer and in Firefox, and watched the screen. On a Mac, Preview and Safari did not move the keyboard to any link in the two of these files tried, or in one DocketHall did not make. |
| 2.4.11 Focus Not Obscured (Minimum) (new in 2.2) | AA | Passed | A script pressed Tab, Shift+Tab, Enter and the scrolling keys in Chromium's PDF viewer and in Firefox, and watched the screen. On a Mac, Preview and Safari did not move the keyboard to any link in the two of these files tried, or in one DocketHall did not make. |
| 2.5.1 Pointer Gestures | A | Does not apply | Nothing in these PDFs needs a special finger movement of its own, such as a pinch or a drawn shape. |
| 2.5.2 Pointer Cancellation | A | Does not apply | Apart from ordinary links, nothing in these PDFs reacts to a click or a tap. |
| 2.5.3 Label in Name | A | Does not apply | These PDFs have no form fields or blanks for typing. |
| 2.5.4 Motion Actuation | A | Does not apply | Nothing in these PDFs responds to moving a device. |
| 2.5.7 Dragging Movements (new in 2.2) | AA | Does not apply | Nothing in these PDFs is dragged. |
| 2.5.8 Target Size (Minimum) (new in 2.2) | AA | Passed | A script found each small link far enough from the others to press. An AI model read each sample and found no fault. |
| 3.1.1 Language of Page | A | Passed | A script found that each file says which language it is in. An AI model read each sample and found no fault. |
| 3.1.2 Language of Parts | AA | Passed | An AI model read each sample and found no fault. |
| 3.2.1 On Focus | A | Does not apply | These PDFs have no form fields or blanks for typing. |
| 3.2.2 On Input | A | Does not apply | These PDFs have no form fields or blanks for typing. |
| 3.2.3 Consistent Navigation | AA | Does not apply | This criterion is about finding your way through a set of documents. Each of these PDFs is a single file that is not part of a set. |
| 3.2.4 Consistent Identification | AA | Does not apply | This criterion is about finding your way through a set of documents. Each of these PDFs is a single file that is not part of a set. |
| 3.2.6 Consistent Help (new in 2.2) | A | Does not apply | This criterion is about finding your way through a set of documents. Each of these PDFs is a single file that is not part of a set. |
| 3.3.1 Error Identification | A | Does not apply | These PDFs have no form fields or blanks for typing. |
| 3.3.2 Labels or Instructions | A | Does not apply | These PDFs have no form fields or blanks for typing. |
| 3.3.3 Error Suggestion | AA | Does not apply | These PDFs have no form fields or blanks for typing. |
| 3.3.4 Error Prevention (Legal, Financial, Data) | AA | Does not apply | These PDFs have no form fields or blanks for typing. |
| 3.3.7 Redundant Entry (new in 2.2) | A | Does not apply | These PDFs have no form fields or blanks for typing. |
| 3.3.8 Accessible Authentication (Minimum) (new in 2.2) | AA | Does not apply | These PDFs ask nobody to sign in. |
| 4.1.1 Parsing | A | Does not apply | W3C's guide to documents (WCAG2ICT) treats this criterion, about errors in markup code, as always met by PDF files. |
| 4.1.2 Name, Role, Value | A | Passed | An AI model read what VoiceOver said for each sample and found no fault. |
| 4.1.3 Status Messages | AA | Does not apply | These PDFs show no status messages. |
<!-- end of PDF test results -->

---

## 4. Feedback & Accommodation Contact

The statement on a city's own site takes the contact details from that city's settings. Until the city adds a phone number or an email address there, it says that none has been published yet and to contact City Hall.

*(A city that publishes this document itself should first replace the placeholders below.)*

- **ADA Coordinator / City Clerk:** `[Name / Title]`
- **Email:** `[accessibility@yourcity.gov]`
- **Phone:** `[Phone Number]`
- **Response Commitment:** We aim to answer within 5 business days, unless the city sets another number from 1 to 30. Weekends and federal holidays do not count.
