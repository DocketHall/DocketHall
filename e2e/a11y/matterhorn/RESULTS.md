# Matterhorn Protocol 1.1: test results for the PDFs that DocketHall makes

Written by `e2e/a11y/tools/matterhorn.py`. Do not edit it by hand.

**Commit:** `8861af2da`  
**Put together:** `2026-12-30T07:47:15Z`  
**Conditions:** 137. Did not pass: 0, Not tested: 0, Passed: 76, Does not apply: 59, No test: 2.  
**Each condition for each kind of PDF:** 2740 results. Did not pass: 0, Not tested: 0, Passed: 1211, Does not apply: 1489, No test: 40.  
**AI judge:** Claude Opus 5.6 and Gemini answered the conditions marked "AI judge". No person judged anything here, and no person has checked its answers.

These are DocketHall's own tests, on 43 made-up samples of 20 kinds of PDF. They are not an independent audit, and **not a certification of PDF/UA**. They do not cover files that a city or anyone else uploads.

The protocol calls 48 conditions work for a person (H). Here a script decides those that the file itself settles, and an AI model the rest. That is less than the protocol asks for.

## What the results mean

- **Passed**: every sample of that kind passed every test listed. For a condition that an AI judge answered, a file with nothing of the kind, such as no formula, also passes.
- **Does not apply**: a script found that no sample holds what the condition is about, or veraPDF found nothing to check. If a later version adds such a thing, the result turns into "Not tested" and `e2e/a11y/tools/wcag-run.sh --check` fails.
- **No test**: the protocol itself gives no test.
- One row can differ by kind. `results.json` has every result.

## How the tests were tested

- **veraPDF** caught at least one planted fault with every rule named below. The faults are 157 files: the PDF/UA-1 part of the [veraPDF corpus](https://github.com/veraPDF/veraPDF-corpus), and one of our own for rule 7.21.4.1-2, which the corpus does not cover. The table says how many files its rules caught ("3 by veraPDF").
- **Each script check** found every fault planted for it, or no report is written, and does not object to a sound file.
- **An AI judge's** answers for a condition count only when that judge caught every fault planted for it. Each judge got the faulty and sound files mixed with the samples, and was not told so of any one file.

## The count

The introduction to version 1.1 says 136 conditions, of which 47 are for people. Its tables list 137 and 48: version 1.1 added 13-008 and the introduction was not changed.

## What these tests do not show

- WeasyPrint ends a paragraph, list or table at the foot of a page and starts a new one on the next, and tags a repeated table header again. A screen reader meets one long table as several.
- A Word file's headings below level 6 become level 6. No sample has one, and 14-005 would turn into "Not tested" if one did.
- 31-010 rests on the license file of the Liberation fonts (SIL Open Font License 1.1) and on the fonts' own flags. No lawyer read it.

## The results

### 01 Real content tagged

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 01-001 Artifact is tagged as real content. | H | Passed | AI judge | 26 of 26 |  |
| 01-002 Real content is marked as artifact. | H | Passed | script (untagged words); AI judge | 27 of 27 |  |
| 01-003 Content marked as Artifact is present inside tagged content. | M | Passed | veraPDF 7.1-1 | 1 by veraPDF |  |
| 01-004 Tagged content is present inside content marked as Artifact. | M | Passed | veraPDF 7.1-2 | 2 by veraPDF |  |
| 01-005 Content is neither marked as Artifact nor tagged as real content. | M | Passed | veraPDF 7.1-3 | 2 by veraPDF |  |
| 01-006 The structure type and attributes of a structure element are not semantically appropriate for the structure element. All of the following structure types must be taken into account: &lt;Document>, &lt;Part>, &lt;Art>, &lt;Sect>, &lt;Div>, &lt;BlockQuote>, &lt;Caption>, &lt;TOC>, &lt;TOCI>, &lt;Index>, &lt;NonStruct>, &lt;Private>, &lt;P>, &lt;H>, &lt;H1>, &lt;H2>, &lt;H3>, &lt;H4>, &lt;H5>, &lt;H6>, &lt;L>, &lt;LI>, &lt;Lbl>, &lt;LBody>, &lt;Table>, &lt;TR>, &lt;TH>, &lt;TD>, &lt;THead>, &lt;TBody>, &lt;TFoot>, &lt;Span>, &lt;Quote>, &lt;Note>, &lt;Reference>, &lt;BibEntry>, &lt;Code>, &lt;Link>, &lt;Annot>, &lt;Ruby>, &lt;Warichu>, &lt;RB>, &lt;RT>, &lt;RP>, &lt;WT>, &lt;WP>, &lt;Figure>, &lt;Formula>, &lt;Form>. | H | Passed | script (bare words, empty elements); AI judge | 29 of 29 |  |
| 01-007 Suspects entry has a value of true. | M | Passed | veraPDF 7.1-4 | 1 by veraPDF |  |

### 02 Role Mapping

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 02-001 One or more non-standard tag’s mapping does not terminate with a standard type. | M | Does not apply | veraPDF 7.1-5 | 3 by veraPDF |  |
| 02-002 The mapping of one or more non-standard types is semantically inappropriate. | H | Does not apply | script (absent: role map) | 1 of 1 |  |
| 02-003 A circular mapping exists | M | Passed | veraPDF 7.1-6 | 2 by veraPDF |  |
| 02-004 One or more standard types are remapped. | M | Passed | veraPDF 7.1-7 | 1 by veraPDF |  |

### 03 Flickering

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 03-001 One or more Actions lead to flickering. | H | Does not apply | script (absent: actions) | 3 of 3 |  |
| 03-002 One or more multimedia objects contain flickering content. | H | Does not apply | script (absent: media) | 5 of 5 |  |
| 03-003 One or more JavaScript actions lead to flickering. | H | Does not apply | script (absent: scripts) | 1 of 1 |  |

### 04 Color and Contrast

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 04-001 Information is conveyed by contrast, color, format or layout, or some combination thereof but the content is not tagged to reflect all meaning conveyed by the use of contrast, color, format or layout, or some combination thereof. | H | Passed | AI judge | 26 of 26 |  |

### 05 Sound

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 05-001 Media annotation present, but audio content not available in another form. | H | Does not apply | script (absent: media) | 5 of 5 |  |
| 05-002 Audio annotation present, but content not available in another form. | H | Does not apply | script (absent: media) | 5 of 5 |  |
| 05-003 JavaScript uses beep function but does not provide another means of notification. | H | Does not apply | script (absent: scripts) | 1 of 1 |  |

### 06 Metadata

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 06-001 Document does not contain an XMP metadata stream | M | Passed | veraPDF 7.1-8 | 1 by veraPDF |  |
| 06-002 The XMP metadata stream in the Catalog dictionary does not include the PDF/UA identifier. | M | Passed | veraPDF 5-1, 5-2, 5-3 | 3 by veraPDF |  |
| 06-003 XMP metadata stream does not contain dc:title | M | Passed | veraPDF 7.1-9 | 1 by veraPDF |  |
| 06-004 dc:title does not clearly identify the document | H | Passed | script (title); AI judge | 27 of 27 |  |

### 07 Dictionary

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 07-001 ViewerPreferences dictionary of the Catalog dictionary does not contain a DisplayDocTitle entry. | M | Passed | veraPDF 7.1-10 | 2 by veraPDF |  |
| 07-002 ViewerPreferences dictionary of the Catalog dictionary contains a DisplayDocTitle entry with a value of false. | M | Passed | veraPDF 7.1-10 | 2 by veraPDF |  |

### 08 OCR Validation

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 08-001 OCR-generated text contains significant errors. | H | Does not apply | script (absent: hidden text) | 1 of 1 |  |
| 08-002 OCR-generated text is not tagged | H | Does not apply | script (absent: hidden text) | 1 of 1 |  |

### 09 Appropriate Tags

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 09-001 Tags are not in logical reading order. | H | Passed | script (order); AI judge | 27 of 27 |  |
| 09-002 Structure elements are nested in a semantically inappropriate manner. (e.g., a table inside a heading). | H | Passed | AI judge | 26 of 26 |  |
| 09-003 The structure type (after applying any role- mapping as necessary) of a structure element is not semantically appropriate. | H | Passed | As 01-006 | 29 of 29 |  |
| 09-004 A table-related structure element is used in a way that does not conform to the syntax defined in ISO 32000-1, Table 337. | M | Passed | veraPDF 7.2-3, 7.2-4, 7.2-5, 7.2-6, 7.2-7, 7.2-8, 7.2-9, 7.2-10, 7.2-11, 7.2-12, 7.2-13, 7.2-14, 7.2-16, 7.2-36, 7.2-37, 7.2-38, 7.2-39, 7.2-42, 7.2-43 | 22 by veraPDF | Passed for all but these. Does not apply: Agenda summaries, Meeting minutes, Resolutions, ordinances, proclamations and memos, Single sections of the city code. |
| 09-005 A list-related structure element is used in a way that does not conform to Table 336 in ISO 32000-1. | M | Passed | veraPDF 7.2-17, 7.2-18, 7.2-19, 7.2-20, 7.2-40 | 7 by veraPDF | Does not apply for all but these. Passed: Agenda packets, Agenda summaries, Attachments that DocketHall turns into PDFs, The full city code, Single sections of the city code, Permit summaries. |
| 09-006 A TOC-related structure element is used in a way that does not conform to Table 333 in ISO 32000-1. | M | Passed | veraPDF 7.2-26, 7.2-27, 7.2-28 | 4 by veraPDF | Does not apply for all but these. Passed: Agenda packets, The full city code. |
| 09-007 A Ruby-related structure element is used in a way that does not conform to Table 338 in ISO 32000-1. | M | Does not apply | script (absent: east asian tags) | 2 of 2 |  |
| 09-008 A Warichu-related structure element is used in a way that does not conform to Table 338 in ISO 32000-1. | M | Does not apply | script (absent: east asian tags) | 2 of 2 |  |

### 10 Character Mappings

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 10-001 Character code cannot be mapped to Unicode. | M | Passed | veraPDF 7.21.7-1 | 2 by veraPDF |  |

### 11 Declared Natural Language

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 11-001 Natural language for text in page content cannot be determined. | M | Passed | veraPDF 7.2-34, 7.2-29 | 22 by veraPDF |  |
| 11-002 Natural language for text in Alt, ActualText and E attributes cannot be determined. | M | Passed | veraPDF 7.2-21, 7.2-22, 7.2-23, 7.2-30, 7.2-31, 7.2-32 | 6 by veraPDF |  |
| 11-003 Natural language in the Outline entries cannot be determined. | M | Passed | veraPDF 7.2-2 | 21 by veraPDF |  |
| 11-004 Natural language in the Contents entry for annotations cannot be determined. | M | Passed | veraPDF 7.2-24 | 1 by veraPDF | Does not apply for all but these. Passed: Agenda packets, The full city code. |
| 11-005 Natural language in the TU entry for form fields cannot be determined. | M | Does not apply | veraPDF 7.2-25 | 1 by veraPDF |  |
| 11-006 Natural language for document metadata cannot be determined. | M | Passed | veraPDF 7.2-33 | 1 by veraPDF |  |
| 11-007 Natural language is not appropriate. | H | Passed | script (language); AI judge | 14 of 14 |  |

### 12 Stretchable Characters

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 12-001 Stretched characters are not represented appropriately. | H | Does not apply | script (absent: stretched) | 1 of 1 |  |

### 13 Graphics

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 13-001 Graphics objects other than text objects and artifacts are not tagged with a &lt;Figure> tag. | H | Passed | script (pictures); AI judge | 15 of 15 |  |
| 13-002 A link with a meaningful background does not include alternative text describing both the link and the graphic’s purpose. | H | Does not apply | script (absent: picture links) | 1 of 1 |  |
| 13-003 A caption is not tagged with a &lt;Caption> tag. | H | Passed | AI judge | 13 of 13 |  |
| 13-004 &lt;Figure> tag alternative or replacement text missing. | M | Passed | veraPDF 7.3-1 | 2 by veraPDF | Does not apply for all but these. Passed: Agenda packets, Meeting minutes, Attachments that DocketHall turns into PDFs, Single sections of the city code, Permit summaries, Certificates of compliance. |
| 13-005 ActualText used for a &lt;Figure> for which alternative text is more appropriate. | H | Does not apply | script (absent: replacement text) | 1 of 1 |  |
| 13-006 Graphics objects that possess semantic value only within a group of graphics objects is tagged on its own. | H | Passed | script (has pictures); AI judge | 14 of 14 | Does not apply for all but these. Passed: Agenda packets, Meeting minutes, Attachments that DocketHall turns into PDFs, Single sections of the city code, Permit summaries, Certificates of compliance. |
| 13-007 A more accessible representation is not used. | H | Passed | script (has pictures); AI judge | 14 of 14 | Does not apply for all but these. Passed: Agenda packets, Meeting minutes, Attachments that DocketHall turns into PDFs, Single sections of the city code, Permit summaries, Certificates of compliance. |
| 13-008 ActualText not present when a &lt;Figure> is intended to be consumed primarily as text. | H | Passed | script (has pictures); AI judge | 14 of 14 | Does not apply for all but these. Passed: Agenda packets, Meeting minutes, Attachments that DocketHall turns into PDFs, Single sections of the city code, Permit summaries, Certificates of compliance. |

### 14 Headings

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 14-001 Headings are not tagged. | H | Passed | AI judge | 13 of 13 |  |
| 14-002 Does use numbered headings, but the first heading tag is not &lt;H1>. | M | Passed | veraPDF 7.4.2-1 | 2 by veraPDF |  |
| 14-003 Numbered heading levels in descending sequence are skipped (Example: &lt;H3> follows directly after &lt;H1>). | M | Passed | veraPDF 7.4.2-1 | 2 by veraPDF |  |
| 14-004 Numbered heading tags do not use Arabic numerals and are not role mapped to heading types that do use Arabic numerals. | H | Passed | script (heading tags) | 2 of 2 |  |
| 14-005 Content representing a 7th level (or higher) heading does not use an &lt;H7> (or higher) tag. | H | Does not apply | script (absent: deep headings) | 1 of 1 |  |
| 14-006 A node contains more than one &lt;H> tag. | M | Passed | veraPDF 7.4.4-1 | 1 by veraPDF |  |
| 14-007 Document uses both &lt;H> and &lt;H#> tags. | M | Passed | veraPDF 7.4.4-2, 7.4.4-3 | 4 by veraPDF |  |

### 15 Tables

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 15-001 A row has a header cell, but that header cell is not tagged as a header. | H | Passed | script (has tables); AI judge | 14 of 14 | Passed for all but these. Does not apply: Agenda summaries, Meeting minutes, Resolutions, ordinances, proclamations and memos, Single sections of the city code. |
| 15-002 A column has a header cell, but that header cell is not tagged as a header. | H | Passed | script (has tables); AI judge | 14 of 14 | Passed for all but these. Does not apply: Agenda summaries, Meeting minutes, Resolutions, ordinances, proclamations and memos, Single sections of the city code. |
| 15-003 In a table not organized with Headers attributes and IDs, a &lt;TH> cell does not contain a Scope attribute. | M | Passed | veraPDF 7.5-1, 7.5-2 | 4 by veraPDF | Passed for all but these. Does not apply: Agenda summaries, Meeting minutes, Resolutions, ordinances, proclamations and memos, Single sections of the city code. |
| 15-004 Content is tagged as a table for information that is not organized in rows and columns. | H | Passed | script (has tables); AI judge | 14 of 14 | Passed for all but these. Does not apply: Agenda summaries, Meeting minutes, Resolutions, ordinances, proclamations and memos, Single sections of the city code. |
| 15-005 A given cell’s header cannot be unambiguously determined. | H | Passed | script (cell headers); script (has tables); AI judge | 16 of 16 | Passed for all but these. Does not apply: Agenda summaries, Meeting minutes, Resolutions, ordinances, proclamations and memos, Single sections of the city code. |

### 16 Lists

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 16-001 List is an ordered list, but no value for the ListNumbering attribute is present. | H | Passed | script (list numbering) | 3 of 3 | Does not apply for all but these. Passed: Agenda packets, Attachments that DocketHall turns into PDFs, The full city code, Single sections of the city code. |
| 16-002 List is an ordered list, but the ListNumbering value is not one of the following: Decimal, UpperRoman, LowerRoman, UpperAlpha, LowerAlpha. | H | Passed | script (list numbering) | 3 of 3 | Does not apply for all but these. Passed: Agenda packets, Attachments that DocketHall turns into PDFs, The full city code, Single sections of the city code. |
| 16-003 Content is a list but is not tagged as a list. | H | Passed | AI judge | 26 of 26 |  |

### 17 Mathematical Expressions

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 17-001 Content is a mathematical expression but is not tagged with a &lt;Formula> tag. | H | Passed | AI judge | 13 of 13 |  |
| 17-002 &lt;Formula> tag is missing an Alt attribute. | M | Does not apply | veraPDF 7.7-1 | 2 by veraPDF |  |
| 17-003 Unicode mapping requirements are not met. | M | Passed | veraPDF 7.21.7-1 | 2 by veraPDF |  |

### 18 Page Headers and Footers

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 18-001 Headers and footers are not marked as pagination artifacts. | H | Passed | script (page furniture); AI judge | 17 of 17 |  |
| 18-002 Header or footer artifacts are not classified as Header or Footer subtypes. | H | Passed | script (page furniture) | 4 of 4 | Passed for all but these. Does not apply: Attachments that DocketHall turns into PDFs. |

### 19 Notes and References

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 19-001 Footnotes or endnotes are not tagged as &lt;Note>. | H | Passed | AI judge | 13 of 13 |  |
| 19-002 References are not tagged as &lt;Reference>. | H | Passed | AI judge | 13 of 13 |  |
| 19-003 ID entry of the &lt;Note> tag is not present. | M | Passed | veraPDF 7.9-1 | 2 by veraPDF | Does not apply for all but these. Passed: Attachments that DocketHall turns into PDFs. |
| 19-004 ID entry of the &lt;Note> tag is non-unique. | M | Passed | veraPDF 7.9-2 | 1 by veraPDF | Does not apply for all but these. Passed: Attachments that DocketHall turns into PDFs. |

### 20 Optional Content

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 20-001 Name entry is missing or has an empty string as its value in an Optional Content Configuration Dictionary in the Configs entry in the OCProperties entry in the Catalog dictionary. | M | Does not apply | veraPDF 7.10-1 | 2 by veraPDF |  |
| 20-002 Name entry is missing or has an empty string as its value in an Optional Content Configuration Dictionary that is the value of the D entry in the OCProperties entry in the Catalog dictionary. | M | Does not apply | veraPDF 7.10-1 | 2 by veraPDF |  |
| 20-003 An AS entry appears in an Optional Content Configuration Dictionary. | M | Does not apply | veraPDF 7.10-2 | 1 by veraPDF |  |

### 21 Embedded Files

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 21-001 The file specification dictionary for an embedded file does not contain F and UF entries. | M | Does not apply | veraPDF 7.11-1 | 6 by veraPDF |  |

### 22 Article Threads

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 22-001 Article threads do not reflect logical reading order. | H | Does not apply | script (absent: threads) | 1 of 1 |  |

### 23 Digital Signatures

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 23-001 No test specific to digital signatures is required, however other provisions apply (form fields). | – | No test | The protocol gives no test |  |  |

### 24 Non-Interactive Forms

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 24-001 Non-interactive forms are not tagged with the PrintFields attribute. | H | Passed | script (printed fields); AI judge | 28 of 28 |  |

### 25 XFA

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 25-001 File contains the dynamicRender element with value “required”. | M | Does not apply | veraPDF 7.15-1; script (absent: form fields) | 1 by veraPDF; 1 of 1 |  |

### 26 Security

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 26-001 The file is encrypted but does not contain a P entry in its encryption dictionary. | M | Does not apply | veraPDF 7.16-1 | 1 by veraPDF |  |
| 26-002 The file is encrypted and does contain a P entry but the 10th bit position of the P entry is false. | M | Does not apply | veraPDF 7.16-1 | 1 by veraPDF |  |

### 27 Navigation

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 27-001 No tests specific to navigation are required; use appropriate semantics. | – | No test | The protocol gives no test |  |  |

### 28 Annotations

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 28-001 An annotation is not in correct reading order. | H | Passed | script (link places) | 2 of 2 | Does not apply for all but these. Passed: Agenda packets, The full city code. |
| 28-002 An annotation, other than of subtype Widget, Link and PrinterMark, is not a direct child of an &lt;Annot> structure element. | M | Passed | veraPDF 7.18.1-1 | 1 by veraPDF | Does not apply for all but these. Passed: Agenda packets, The full city code. |
| 28-003 An annotation is used for visual formatting but is not tagged according to its semantic function. | H | Passed | script (link places) | 2 of 2 | Does not apply for all but these. Passed: Agenda packets, The full city code. |
| 28-004 An annotation, other than of subtype Widget, does not have a Contents entry and does not have an alternative description (in the form of an Alt entry in the enclosing structure element). | M | Passed | veraPDF 7.18.1-2 | 5 by veraPDF | Does not apply for all but these. Passed: Agenda packets, The full city code. |
| 28-005 A form field does not have a TU entry and does not have an alternative description (in the form of an Alt entry in the enclosing structure element). | M | Does not apply | veraPDF 7.18.1-3; script (absent: form fields) | 4 by veraPDF; 1 of 1 |  |
| 28-006 An annotation with subtype undefined in ISO 32000 does not meet 7.18.1. | M | Does not apply | veraPDF 7.18.1-1, 7.18.1-2; script (absent: other annotations) | 6 by veraPDF; 4 of 4 |  |
| 28-007 An annotation of subtype TrapNet exists. | M | Does not apply | veraPDF 7.18.2-1 | 1 by veraPDF |  |
| 28-008 A page containing an annotation does not contain a Tabs entry. | M | Passed | veraPDF 7.18.3-1 | 2 by veraPDF |  |
| 28-009 A page containing an annotation has a Tabs entry with a value other than S. | M | Passed | veraPDF 7.18.3-1 | 2 by veraPDF |  |
| 28-010 A widget annotation is not nested within a &lt;Form> tag. | M | Does not apply | veraPDF 7.18.4-1; script (absent: form fields) | 1 by veraPDF; 1 of 1 |  |
| 28-011 A link annotation is not nested within a &lt;Link> tag. | M | Passed | veraPDF 7.18.5-1 | 1 by veraPDF | Does not apply for all but these. Passed: Agenda packets, The full city code. |
| 28-012 A link annotation does not include an alternate description in its Contents entry. | M | Passed | veraPDF 7.18.5-2 | 2 by veraPDF | Does not apply for all but these. Passed: Agenda packets, The full city code. |
| 28-013 An IsMap entry is present with a value of true but the functionality is not provided in some other way. | H | Does not apply | script (absent: image maps) | 1 of 1 |  |
| 28-014 CT entry is missing from the media clip data dictionary. | M | Does not apply | veraPDF 7.18.6.2-1; script (absent: media) | 1 by veraPDF; 5 of 5 |  |
| 28-015 Alt entry is missing from the media clip data dictionary. | M | Does not apply | veraPDF 7.18.6.2-2; script (absent: media) | 2 by veraPDF; 5 of 5 |  |
| 28-016 File attachment annotations do not conform to 7.11. | M | Does not apply | veraPDF 7.11-1; script (absent: other annotations) | 6 by veraPDF; 4 of 4 |  |
| 28-017 A PrinterMark annotation is included in the logical structure. | M | Does not apply | veraPDF 7.18.8-1; script (absent: other annotations) | 1 by veraPDF; 4 of 4 |  |
| 28-018 The appearance stream of a PrinterMark annotation is not marked as Artifact. | M | Does not apply | script (absent: other annotations) | 4 of 4 |  |

### 29 Actions

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 29-001 A script requires specific timing for individual keystrokes. | H | Does not apply | script (absent: scripts) | 1 of 1 |  |

### 30 XObjects

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 30-001 A reference XObject is present. | M | Does not apply | veraPDF 7.20-1 | 1 by veraPDF |  |
| 30-002 Form XObject contains MCIDs and is referenced more than once. | M | Does not apply | veraPDF 7.20-2 | 1 by veraPDF |  |

### 31 Fonts

| Condition | Type | Result | Tested | Planted faults caught | Notes |
|---|---|---|---|---|---|
| 31-001 A Type 0 font dictionary with encoding other than Identity-H and Identity-V has values for Registry in both CIDSystemInfo dictionaries that are not identical. | M | Does not apply | veraPDF 7.21.3.1-1; script (absent: other encodings) | 4 by veraPDF; 1 of 1 |  |
| 31-002 A Type 0 font dictionary with encoding other than Identity-H and Identity-V has values for Ordering in both CIDSystemInfo dictionaries that are not identical. | M | Does not apply | veraPDF 7.21.3.1-1; script (absent: other encodings) | 4 by veraPDF; 1 of 1 |  |
| 31-003 A Type 0 font dictionary with encoding other than Identity-H and Identity-V has a value for Supplement in the CIDSystemInfo dictionary of the CID font that is less than the value for Supplement in the CIDSystemInfo dictionary of the CMap. | M | Does not apply | veraPDF 7.21.3.1-1; script (absent: other encodings) | 4 by veraPDF; 1 of 1 |  |
| 31-004 A Type 2 CID font contains neither a stream nor the name Identity as the value of the CIDToGIDMap entry. | M | Passed | script (cid maps) | 2 of 2 |  |
| 31-005 A Type 2 CID font does not contain a CIDToGIDMap entry. | M | Passed | veraPDF 7.21.3.2-1 | 3 by veraPDF |  |
| 31-006 A CMap is neither listed as described in ISO 32000- 1:2008, 9.7.5.2, Table 118 nor is it embedded. | M | Does not apply | veraPDF 7.21.3.3-1; script (absent: other encodings) | 2 by veraPDF; 1 of 1 |  |
| 31-007 The WMode entry in a CMap dictionary is not identical to the WMode value in the CMap stream. | M | Does not apply | veraPDF 7.21.3.3-2; script (absent: other encodings) | 2 by veraPDF; 1 of 1 |  |
| 31-008 A CMap references another CMap which is not listed in ISO 32000-1:2008, 9.7.5.2, Table 118. | M | Does not apply | veraPDF 7.21.3.3-3; script (absent: other encodings) | 1 by veraPDF; 1 of 1 |  |
| 31-009 For a font used by text intended to be rendered the font program is not embedded. | M | Passed | veraPDF 7.21.4.1-1 | 1 by veraPDF |  |
| 31-010 A font program is embedded that is not legally embeddable for unlimited, universal rendering. | H | Passed | script (font licenses) | 1 of 1 |  |
| 31-011 For a font used by text the font program is embedded but it does not contain glyphs for all of the glyphs referenced by the text used for rendering. | M | Passed | veraPDF 7.21.4.1-2 | 1 by veraPDF |  |
| 31-012 The FontDescriptor dictionary of an embedded Type 1 font contains a CharSet string, but at least one of the glyphs present in the font program is not listed in the CharSet string. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-013 The FontDescriptor dictionary of an embedded Type 1 font contains a CharSet string, but at least one of the glyphs listed in the CharSet string is not present in the font program. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-014 The FontDescriptor dictionary of an embedded CID font contains a CIDSet string, but at least one of the glyphs present in the font program is not listed in the CIDSet string. | M | Does not apply | script (absent: cid sets) | 1 of 1 |  |
| 31-015 The FontDescriptor dictionary of an embedded CID font contains a CIDSet string, but at least one of the glyphs listed in the CIDSet string is not present in the font program. | M | Does not apply | script (absent: cid sets) | 1 of 1 |  |
| 31-016 For one or more glyphs, the glyph width information in the font dictionary and in the embedded font program differ by more than 1/1000 unit. | M | Passed | veraPDF 7.21.5-1 | 2 by veraPDF |  |
| 31-017 A non-symbolic TrueType font is used for rendering, but none of the cmap entries in the embedded font program is a non-symbolic cmap. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-018 A non-symbolic TrueType font is used for rendering, but for at least one glyph to be rendered the glyph cannot be looked up by any of the non-symbolic cmap entries in the embedded font program. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-019 The font dictionary for a non-symbolic TrueType font does not contain an Encoding entry. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-020 The font dictionary for a non-symbolic TrueType font contains an Encoding dictionary which does not contain a BaseEncoding entry. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-021 The value for either the Encoding entry or the BaseEncoding entry in the Encoding dictionary in a non-symbolic TrueType font dictionary is neither MacRomanEncoding nor WinAnsiEncoding. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-022 The Differences array in the Encoding entry in a non-symbolic TrueType font dictionary contains one or more glyph names which are not listed in the Adobe Glyph List. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-023 The Differences array is present in the Encoding entry in a non-symbolic TrueType font dictionary but the embedded font program does not contain a (3,1) Microsoft Unicode cmap. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-024 The Encoding entry is present in the font dictionary for a symbolic TrueType font. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-025 The embedded font program for a symbolic TrueType font contains no cmap. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-026 The embedded font program for a symbolic TrueType font contains more than one cmap, but none of the cmap entries is a (3,0) Microsoft Symbol cmap. | M | Does not apply | script (absent: simple fonts) | 3 of 3 |  |
| 31-027 A font dictionary does not contain the ToUnicode entry and none of the following is true: ■ the font uses MacRomanEncoding, MacExpertEncoding or WinAnsiEncoding ■ the font is a Type 1 or Type 3 font and the glyph names of the glyphs referenced are all contained in the Adobe Glyph List or the set of named characters in the Symbol font, as defined in ISO 32000-1:2008, Annex D ■ the font is a Type 0 font, and its descendant CIDFont uses Adobe-GB1, Adobe-CNS1, Adobe-Japan1 or Adobe-Korea1 character collections ■ the font is a non-symbolic TrueType font | M | Passed | veraPDF 7.21.7-1 | 2 by veraPDF |  |
| 31-028 One or more Unicode values specified in the ToUnicode CMap are zero (0). | M | Passed | veraPDF 7.21.7-2 | 3 by veraPDF |  |
| 31-029 One or more Unicode values specified in the ToUnicode CMap are equal to either U+FEFF or U+FFFE. | M | Passed | veraPDF 7.21.7-2 | 3 by veraPDF |  |
| 31-030 One or more characters used in text showing operators reference the .notdef glyph. | M | Passed | veraPDF 7.21.8-1 | 2 by veraPDF |  |

## Kinds of PDF tested

- Agenda packets
- Agenda summaries
- Meeting minutes
- Attachments that DocketHall turns into PDFs
- Resolutions, ordinances, proclamations and memos
- The full city code
- Single sections of the city code
- Permit summaries
- Permit receipts and fee statements
- Certificates of occupancy
- Certificates of compliance
- Violation notices
- Hearing letters to neighbors
- Bill receipts
- Utility statements
- Inspector permit and fee reports
- Assessor permit logs
- Building inspection summaries
- Delinquent utility tax rolls
- Form submissions

## Source

The conditions are from the [Matterhorn Protocol 1.1, PDF/UA-1 Failure Conditions](https://pdfa.org/resource/the-matterhorn-protocol/), © 2021 PDF Association, under the [Creative Commons Attribution 4.0 International license](https://creativecommons.org/licenses/by/4.0/). Line breaks were removed and two typing errors in 01-006 were mended. The PDF Association has not seen or approved this test.

How to repeat the tests: `e2e/a11y/RUNNING.md`.
