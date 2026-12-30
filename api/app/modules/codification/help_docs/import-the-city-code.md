---
slug: import-the-city-code
title: Import the city code and fix problems
category: Records, Code & Calendar
audience: staff
type: howto
sort_order: 372
routes: [codification-admin]
---

Load many sections at once from PDF files, a folder, a .zip file or your old website.

## Who can do this

Staff with permission to manage the city code.

## Before you start

- Have the PDFs, or the web address that links to them.
- Try one chapter first, so you can see how your files are read.

## Steps

1. Open [**City Code Editor**](/app/codification-admin) and select **Bulk Import & Codify Studio**.
2. Choose a **Target Chapter**, or leave it on automatic detection.
3. Leave **Publish immediately** and **Overwrite existing** unchecked, as they are at first, so you can review before anything changes. Leave **OCR fallback** checked, so that scanned pages are read too.
4. For files, stay on **Upload PDFs / Folder / .zip**. Use **Select PDF / .zip Files** or **Select Folder**, then **Analyze & Preview Tree**.
5. For a website, select **Crawl Website / Bulk URLs**, enter the address and select **Scan Webpage for PDFs**. Choose the links, then select **Analyze Selected**.
6. In the preview, correct section numbers and titles. Use **Flatten into 1 Doc** or **Remove** where the split is wrong.
   If two sections have the same number, the preview names them and their files. You cannot save until you renumber or remove one.
7. Select **Commit Preview Into City Code**.
8. Read the result and any problem list under it.
9. Open each imported section and compare it with its PDF.

**Bulk Import & Codify Now** and **Import & Codify Selected** skip the preview. Use them only when you have tested your files.

## What happens next

- New sections are saved as drafts, unless you chose to publish immediately.
- Check **Overwrite existing** only when you mean to replace sections you already have. Sections that are already public are left unchanged when you import drafts, and the result lists them.
- An import that overwrites or publishes asks you first, once for all your files. Subscribers are not emailed about an import.

- The number and title come from the heading in the PDF. The file name is used only when the PDF has no clear section heading.
- When new text replaces old text and the new PDF cannot be attached, the old PDF is removed. Residents then download a PDF made from the new text. If the text is the same, the old PDF stays.

## How to undo it

There is no undo for an import. Select the imported sections on **Code Tree & Editor** and use **Delete**. Sections that were overwritten keep their earlier text in the revision history.

## If something goes wrong

- A list headed "could not be processed": fix or re-save those files and import only them.
- A list headed "Please check": open the named sections and compare them with the PDF.
- "only PDF files can be imported": the named files were skipped. Save them as PDFs, then import those.
- "no text was found under the heading": the section would be empty. Compare it with the PDF and add the text.
- "numbered 403 from its heading, not 001 from the file name": the two disagree. Check the number against the PDF.
- "sections have the same number": nothing was saved. Use **Analyze & Preview Tree** or **Analyze Selected**, then renumber or remove one.
- Garbled or empty text: import again with **OCR fallback**, or use **Import Text from PDF (OCR fallback)** inside the section.
- Too many files or too large: import in smaller groups.
- A message that names a section and a limit, such as a text of more than 500,000 characters: nothing in that group was saved. Shorten or split the section in the preview or in the PDF, then import again.
- "the title was shortened": a paragraph was probably read as a heading. Compare the section with its PDF.
- "looking up their websites took too long": paste fewer addresses at a time.
- PDFs fail the accessibility policy: the text is imported without them, and the result names each one. Fix the files and attach them to their sections.

## Related

- [Add to the city code](add-to-the-city-code.md)
- [Amend and publish the city code](amend-and-publish-the-city-code.md)
