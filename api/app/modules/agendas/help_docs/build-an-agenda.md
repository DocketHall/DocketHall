---
slug: build-an-agenda
title: Build an agenda and packet
category: Agendas & Meetings
audience: staff
type: howto
sort_order: 320
routes: [agendas]
---

Make a new meeting agenda, add its items and attach the files that go in the packet.

## Who can do this

Staff with permission to manage agendas. Agendas must be turned on.

## Before you start

- Boards and sections are set up. See [Set up agenda preferences and templates](agenda-preferences-and-templates.md).
- Have the meeting date and the supporting files.

## Steps

1. Open [**Manage Agendas**](/app/agendas) and select **+ New Agenda**.
2. Fill in **Meeting Name**, **Governing Body** and **Meeting Date**. Set **Meeting Time** if needed.
3. To reuse a past layout, pick one in **Start From Template**. It fills in its meeting time unless you have typed one.
4. Select **Create Agenda**.
5. On **Build & Items**, fill in **Section** and **Item Title**. Add a summary, presenter, recommended motion and fiscal impact if you have them.
6. Select **Add Item**. It goes at the end of its section. If the last item is the adjournment, a new item goes before it.
7. On the item, choose a file under **Attachment file** and select **Upload Document**. PDF, Word, Excel, PowerPoint, image and text files can be attached. You can also drag files onto the item. PDF, Word, Excel and PowerPoint files are checked for accessibility as they are uploaded.
8. For an image, write an **Image description**. The agenda cannot be published without it.
9. To type a short report instead, open **Or add inline text / notes as a PDF document**. To start from your wording, open **Draft Resolution / Ordinance from Template (PDF)**.
10. Drag items, or use the arrow buttons, to put them in order.
11. Select **Packet & Publish**, then **Full Packet PDF**, and read it through. Attached PDFs are links in it. For one file to print, with the attached PDFs at the end, select **Print Full Packet PDF**.

To start from a past meeting, open the ⋯ menu next to it in the list and select **Clone**. The copy has the items but not their attached files, and a message says how many files stayed behind.

## What happens next

- The agenda stays private until you [publish it](publish-agenda.md).
- The packet is put together from your items and files each time you open it.
- The meeting is at the **Meeting Location** in the agenda preferences. If that facility is rented then, a message names the reservation when you create, copy or reschedule the meeting. The meeting is still saved. With no **Meeting Location**, the message names every rental that day.

## How to undo it

- **Remove Item** deletes an item and its files. **To Backlog** takes it off this agenda and keeps it.
- **Delete**, in the ⋯ menu next to an agenda in the list, removes it. Its items move to the backlog, except those without files that are also, unchanged, in the backlog or on another agenda.

## If something goes wrong

- A Word, Excel or PowerPoint file is refused for accessibility: the message says what is wrong. Fix the source file and upload it again. An administrator can give a reason and select **Accept the File**. The reason is kept in the audit log.
- A PDF fails accessibility checks on a draft agenda: it is still saved with **Needs accessibility fix**. Select **Fix Accessibility** to run OCR or publish a **Web version** before publishing the agenda. Under the strict rule, publishing waits until each attached PDF passes, has an approved **Web version**, or is accepted by an administrator with a reason.
- Markdown (.md) files render formatted headings, lists, links, bold, italic and code blocks in the packet.
- "This file is too large to show in the packet": unpacked, an Office file can hold up to 25 MB, 10 MB for one picture or other part, and 500 parts. Compress its pictures, remove video and sound, split it, or attach a PDF.
- "This file is damaged and could not be read": open it in the program that made it, save a new copy and upload that.
- A PowerPoint chart is a table in the packet: the packet shows the numbers stored with the chart. A chart without stored numbers, or a diagram, has a note on its slide. Attach a PDF of the slides if people need to see the drawing.
- A PDF is stored with an accessibility warning: use **Check PDF** to see why.
- "This agenda is finalized and cannot be changed": see [Amend or withdraw a published agenda](amend-or-withdraw-an-agenda.md).

## Related

- [Bring in items or an existing agenda](import-an-agenda.md)
- [Work the submission backlog](work-the-submission-backlog.md)
- [Publish a meeting agenda](publish-agenda.md)
