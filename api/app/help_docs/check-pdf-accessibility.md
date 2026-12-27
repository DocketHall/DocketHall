---
slug: check-pdf-accessibility
title: Check and fix PDF accessibility
category: Administration
audience: admin
type: howto
sort_order: 230
routes: [pdf-accessibility]
---

Find files that people using screen readers cannot read, and fix or replace them.

## Who can do this

Staff with permission to manage city settings can use every tab. The list shows only the documents you can already manage: agendas, notices, city code, records, permits, complaints or records requests.

Staff who manage agendas, but not city settings, see two tabs: **Accessibility Requests** and **Check a File**.

Staff who manage notices, city code, records, permits or complaints see **Check a File**.

## Before you start

- Keep the original files, such as the word-processor document. Fixing the original is usually best.
- Ask your city attorney which rules and dates apply to you. DocketHall uses 26 Apr 2028 as the compliance date until you change it on the **Policy & SLA** tab. The ADA rule gives that date to governments with fewer than 50,000 people and to special district governments. Larger ones have 26 Apr 2027.

## Steps

### Judge what the checks cannot

Automatic checks can find nothing in a file that a screen reader user still cannot follow. The results list what a person must judge:

- Reading order: a screen reader reads things in an order that makes sense.
- Headings: each real heading is marked as one, and nothing else is.
- Picture descriptions: each says what its picture shows or does.
- Links: each makes sense when heard alone.
- Color and contrast: text is easy to read, and nothing depends on color alone.

### Find and fix files

1. Open [**PDF Accessibility**](/app/pdf-accessibility).
2. On the **Stored Files** tab, select **Rescan PDFs**. If another scan is still running, the page says so and starts by itself when there is room.
3. Read the findings. Select **Check More PDFs** to go further.
4. Select **Fix metadata and OCR** beside a PDF to set the title and add text to scanned pages. This does not add headings or table structure. A message shows what changed and what is still wrong.
   - A language you enter must be a real code, such as en-US or es. A fix does not guess the document's language, and it does not make headings or bookmarks.
   - Text read from a scanned page can be wrong. Check names, amounts and dates.
   - A title that does not match the record can mean that the wrong file was attached.
   - A scan with a typed stamp or filing line on it gains the words of the scan, and the typed words stay as they are. A photo with a caption usually gains nothing.
   - If the file already has tags, the added words are outside them, and a screen reader may skip them. Publish a web version instead.
   - A message can say that a page has marks beside the text that OCR could not read, such as a number in a table. Compare that page with the original.
   - A scan that is sideways or upside down is not read. Turn it upright, then upload the file again.
   - OCR reads English and Spanish. Text in another language, and handwriting, can come out wrong.
   - A PDF with a digital signature or a password is not changed. Fix the original document instead.
5. When you have checked a file yourself, select **Mark reviewed** and write what you checked. You cannot do this while a check fails.

### Files that are only checked

Permit documents, property surveys, contractor documents and records-request responses are private. Complaint files are also private, unless a file is made public. The list shows what the checks find. You cannot change these files from the list or publish a web version of them. The permit, property, contractor and complaint screens show an **Accessibility warning** for a file with a problem. When you upload a records-request response that has a problem, you are asked whether to send it. Confidential complaint files are not listed. No upload from a resident is refused for accessibility.

### Publish a web version

1. Select **Web version** beside a PDF. The PDF is converted, and nothing is published yet. Files that are only checked do not have this button.
2. Compare the text with the PDF and correct it. Automatic conversion makes mistakes, so an unchanged conversion cannot be approved, and changes to spacing or styling do not count. Add anything listed as not converted, and replace any note such as "Image not copied: no description". Enter the language as a short code, such as en or es.
3. Select **Save as Draft**. A web version cannot be approved while a table in it has no header cells.
4. Under **What you checked**, select each check you made, and confirm each item that did not convert.
5. Under **What residents get**, choose one:
   - **Publish as a web page and retire the PDF**: residents can no longer open the PDF, but staff still can. This choice is only for records and notice files.
   - **Keep both public**: write why the PDF cannot be fixed or retired.
6. Select **Approve & Publish**.

When a saved web version has notes, they are listed under **Notes kept with this web version**, oldest first: notes saved with a draft, the checks confirmed at each approval, and each **Optional reviewer note**. Each note starts with the date it was added, in the city's time zone. Some may be about earlier text. Residents do not see them.

### Sort files

1. Under **Triage**, choose **Active**, **Archive candidate** or **Exempt**, and then select **Save**. **Exempt** asks which exemption applies, as described below.
2. To change several files, select their checkboxes, then **Set to Archive candidate** or **Set to Active**.

### Exempt a file

An exemption needs a date, every condition and a reason. The date must be before the compliance date. Under **Which exemption applies**, choose one:

- **Archived web content**: an old document, or a scan of old paper, that you keep only for reference, research or recordkeeping. Enter the date of the document, or of the paper it is a scan of. A scan you make today can qualify. The public finds the file only in the **Document archive**, under "Archived documents". Agendas, notices, the city code and records link to it there, and its usual address leads there too.
- **Preexisting document, not in current use**: a file posted here before the compliance date. Once a file is replaced or changed on or after that date, it cannot get this exemption. The file stays where it is, and the **Document archive** also lists it, under "Older documents posted before the compliance date".

A section of the current city code cannot get either exemption, because it is law in use. Repealed text can. The title of a repealed section says so, for example "Dog licenses (repealed)". If the title changes so that it no longer says so, the exemption is removed.

### Decide again on files that lost an exemption

The conditions for **Preexisting document, not in current use** now cover more uses, such as gaining access, and instructions or guides. An update removed each exemption of this kind that was confirmed under the earlier conditions. The files are still public, but they are no longer exempt, and the **Document archive** no longer lists them as older documents. They are now marked **Archive candidate**, and staff must decide again for each one. If you restore an older backup, any of these earlier exemptions in it are removed again. The files stay. **Archived web content** exemptions did not change.

1. On the **Stored Files** tab, open the menu that shows **All triage states** and choose **Archive candidate**. The files shown can include some that staff marked themselves.
2. Open each file and check how people use it now.
3. If every condition is true, choose **Exempt** under **Triage**, fill in the form again and select **Save**. If not, choose **Active** and make the file accessible.

An administrator can see which files lost the exemption, who last saved each exemption and the reason they gave. Open [**Audit Log**](/app/audit) and type preexisting in **Search Actor, Action, or Summary**.

### Other tasks

1. To check a new PDF before you post it, use the **Check a File** tab. It lists each problem that the automatic checks found, with a way to correct it, and what a person must still judge. A file that is locked, signed or too large cannot be changed there, and the page says why.
2. Answer residents on the **Accessibility Requests** tab: **Start**, then **Mark Fulfilled** or **Decline**. Each request shows the day it is due, in the city's time zone. The last two send an email with your resolution note, if the person gave an email address. The page tells you whether an email was sent. When the document has a published web version, the **Mark Fulfilled** email links to it. Otherwise the email has no link and no file, so send the accessible copy yourself and say in the note where to find it: the request cannot be marked fulfilled without a web version or a note. New requests appear on this tab and under the notification bell. If the **Policy & SLA** tab has a **Contact email**, each new request is also emailed there.
3. On the **Policy & SLA** tab, set whether files that fail the checks can be published, and how many business days you allow for a request. Weekends and federal holidays do not count.

### Show the accessibility test results

Your public accessibility statement can show how DocketHall did on each WCAG criterion, and when it was tested. The PDF files DocketHall makes have their own results, in a second table. In the PDF table, the result **Not tested** usually means that testing is not finished: a script may have checked part of it, but other checks are still needed. The **Notes** column lists those checks. No person has checked these PDFs. Scripts, an AI model and recorded screen reader speech judged them. The results change by themselves when DocketHall is updated.

1. To keep your own text, open [**City Pages & Quick Links**](/app/pages-manage) and edit the accessibility statement. Type `{{accessibility_results}}` on a line of its own, where the summary should appear, and save the page. The full tables appear at the end of the statement.
2. To start over with the current text instead, select **Use the current accessibility statement template** on the **Policy & SLA** tab. This replaces everything on the page.

The tests cover DocketHall itself and, in part, the PDF files it makes, which support English only. The tests do not cover your documents, photos, page text or colors, so do not write that your site fully conforms.

## What happens next

Under the strict publishing rule, a PDF, Word, Excel or PowerPoint file that fails the checks is refused when it is added to a meeting packet, a city notice, the city code or public records. A scan with only a stamp or a few lines of typed text on it also counts as failing when text recognition finds a page of text in it. An administrator is shown what is wrong and can accept most such files by giving a reason of at least 8 characters. When text recognition is not sure, as with a photo, a map or a plan, the file is accepted, and the checks here show a warning for it. Other uploads are not refused for accessibility, and files already stored stay as they are. Residents can ask for an accessible version of any file in the **Document archive**.

## How to undo it

- To take a web version offline, open it and select **Unpublish**. It stays as a draft. If it replaced a PDF, the PDF is public again.
- To remove a review, select **Undo review**.
- To end an exemption, choose another triage state and select **Save**. The recorded reason is removed.
- To get a file as it was before it was fixed, select **Original file**.

## If something goes wrong

- A finalized file cannot be changed: it is locked. Publish a web version instead.
- Changing or replacing a file takes its web version offline and removes its exemption. Review the web version, save it again and approve it.
- A Word or other non-PDF file needs work: fix it in the program that made it.
- An old .doc, .xls or .ppt file added to a meeting packet, city notice or public record is refused: save it as .docx, .xlsx or .pptx and upload it again.
- A locked PDF is not checked, even if it opens without a password. It counts as failing. Save a copy without the lock and upload that.
- A file is not listed: packets, minutes and code book PDFs that DocketHall makes itself are not listed. They are made with headings and tables each time the content changes. A notice file on another website is not listed either, because DocketHall does not store it. Check it on that website.
- The list also leaves out some stored files:
   - Word, Excel and PowerPoint files on agenda items
   - files of a proposal that is not yet on an agenda
   - confidential complaint files
   - pictures, and text, CSV and ZIP files
   - proof of address and spot order files
   - files from modules that are turned off
   - kinds of file that you lack permission to manage

## Related

- [Keyboard shortcuts and accessibility features](keyboard-and-accessibility.md)
- [Settings reference](settings-reference.md)
