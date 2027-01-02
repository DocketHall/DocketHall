---
slug: import-past-meetings
title: Import past meetings
category: Agendas & Meetings
audience: staff
type: howto
sort_order: 326
routes: [agendas]
---

Add the agendas, packets and minutes of earlier meetings, many files at a time.

## Who can do this

Staff with permission to manage agendas.

## Before you start

- Put the files in one folder. Each can be up to 100 MB.
- Agendas and packets must be PDFs. Minutes can also be a Word file (.docx), which is made into a PDF. Other Word files can only be attachments. For an old Word file (.doc), open it in Word and save it as a PDF first.
- Check that every board is listed under [**Agenda Preferences**](/app/preferences-agenda).

## Steps

1. Open [**Manage Agendas**](/app/agendas) and select **Import Past Meetings**.
2. Select **Choose Files** or **Choose a Folder**.
3. If the files are from an old WordPress site, select **Choose a WordPress Export** and choose the file that **Tools** > **Export** in WordPress writes. The title of the page that linked each file, such as "2012 Minutes", then helps to fill the boxes. The export stays on your computer.
4. Check each line. The date, the board and the kind come from the name of the file. If the name does not say the board or the kind, the names of its folders are used. What neither says is left empty.
5. Select **Look Inside** to fill empty boxes from the first page of each PDF. This also works for scans, and takes a few seconds for each file. Check what it filled in.
6. To fill the empty boxes of all files at once, use **Board for files that do not say** and **Kind for files that do not say**.
7. Select **Leave Out** for a file that you do not want.
8. Select **Import** and keep the page open until it is done. Files with an empty box stay in the list.

### Publish many meetings at once

1. On **Import Past Meetings**, select **Publish Past Meetings**.
2. Open each meeting that you have not checked. A note marks those that look like closed meetings, and those with many phone numbers, which may list residents.
3. Select **Select All**, or tick the meetings you want. **Select All** leaves out the meetings with such a note and those whose scans are still being read.
4. To show their minutes too, tick **Approve their minutes too, so that residents can read them**.
5. Select **Publish**, read the question and confirm.

Nobody is emailed. A meeting that cannot be published stays in the list with the reason.

## What happens next

- Files with the same board, date and type of meeting go to one agenda. If there is none, a draft is started.
- Nothing is public, and nobody is emailed. Check each agenda, then [publish it](publish-agenda.md). Minutes also need to be [approved](write-and-approve-minutes.md).
- Attachments go to an item named Meeting documents, in the order of the list. The packet is made from them, unless the meeting has an uploaded packet. Residents then get that packet only.
- Scanned pages are read in the background, which can take minutes for each file. A long scan is read in parts, so its first pages are found before its last. A search then finds the words in packets, minutes and attached PDFs. The history of the agenda says when pages could not be read.
- Minutes from a Word file keep their words, and can look different. Compare them with the file. The Word file itself is not kept.
- A name or heading that looks like a closed meeting gets a warning. Not every closed meeting is found, so check the minutes yourself.

## How to undo it

Delete the draft agenda, or open its **PDFs** and remove the uploaded file.

## If something goes wrong

- "The file itself says" another day: the date in the heading is not the one you gave. The file was added. Open the agenda and correct its date if it is wrong.
- "This meeting already has its packet": nothing was replaced. Import the second file as an attachment to keep both.
- "Was already on" an agenda: the same file was imported before, so it was not added again.
- "has 2 agendas for" a day: open the right agenda and add the file there.
- The agenda is published: open it and add the file there, because residents would see it at once.
- The file fails the accessibility checks: your city refuses such PDFs. Correct the file, or ask an administrator to import it with a reason.

## Related

- [Bring in items or an existing agenda](import-an-agenda.md)
- [Write, approve and publish minutes](write-and-approve-minutes.md)
