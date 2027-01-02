---
slug: agenda-preferences-and-templates
title: Set up agenda preferences and templates
category: Agendas & Meetings
audience: staff
type: howto
sort_order: 310
routes: [preferences-agenda]
---

Set your boards, standard sections, packet layout and reusable meeting templates once, so each new agenda starts right.

## Who can do this

Staff with permission to manage agendas. Agendas must be turned on.

## Before you start

- Know the names of your boards and committees and the section headings you use.
- Know your city's posting notice rule. The app does not set it for you.

## Steps

1. Open [**Agenda Preferences**](/app/preferences-agenda).
2. On **Cover Sheet & Timing**, choose whether packets have item cover sheets and page numbers. Fill in **City Name**, **Meeting Location**, **Meeting Time** and any standing notes or footer text.
3. In **Open-Meeting Posting Notice Window**, enter the number of hours your city requires. If your own rules ask for more than the law, enter that: five days are 120 hours. Enter 0 to turn the warning off. It cannot be left empty.
   Under **Newspaper Notices**, fill in the newspaper and how many days before a hearing its notice must be printed. [Ordinances](track-an-ordinance.md) use them.
4. Select **Save Preferences**.
5. Open **Bodies, Sections & Categories**. Add boards with **Add Body** and headings with **Add Section**. Under **Bodies that take proposals**, check each board that members can propose agenda items to. At first, those are the boards with "council" in their name.
6. Under **Agenda Categories**, keep at least one category marked **Final**. Moving an agenda into a **Final** category publishes it. After that, items can no longer be added or removed, and a change to an item's wording marks the agenda Amended.
7. Select **Save Preferences** again.
8. To make a meeting template, open an agenda under [**Manage Agendas**](/app/agendas), open **More Actions** and select **Save as Template**. Your templates are listed under **Meeting Templates**.
9. For resolution, ordinance, proclamation and memo wording, stay on the **Meeting Templates** tab and edit the entries under **Document Templates**. When you make a resolution or an ordinance from a template on an agenda item, **Use Next Number** fills in the number after the last one of the year of the meeting. Check it the first time: it knows only the numbers on your agenda items and under **Ordinances**.

   The resolution and ordinance templates follow the League of Minnesota Cities model documents, and their PDFs are laid out the same way, with signature lines for the mayor and clerk added at the end. Fill in or delete each bracketed blank; a blank left in prints in red. Leave an empty line between paragraphs, and start a paragraph with `[indent]` to indent its first line. Wrap a title in `[title]` and `[/title]`, or a long one in `[title-left]` and `[/title-left]`. `{{passed_date}}` prints the meeting date as "26th day of December, 2026", `{{effective_clause}}` prints "from and after its passage and publication" or the effective date you chose, and `{{city_name_caps}}` prints the city name in capitals.
10. On **Email Notifications**, choose who is told about proposals, comments, speaker sign-ups and published agendas. Then select **Save Notification Routing**. While nobody is chosen for proposals, everyone who manages agendas is emailed.

## What happens next

- Your boards appear when you create an agenda, and your sections are suggested when you add items.
- **Start the Agenda With**, in **New Agenda**, lists the meeting templates of the chosen board. A template keeps the items and their wording, not their attached files. It does not replace a time that you typed.
- Packets made after this use the new cover sheet and footer settings.

## How to undo it

Change the setting and save again. A deleted template cannot be recovered; save a new one from an agenda.

## If something goes wrong

- "is already on the list": the board, section or category has been added before.
- A template name "already exists": give each meeting and document template its own name.
- A new agenda cannot use a board: add the board under **Governing Bodies** and save.
- "Body must be one of the configured agenda bodies": the board was removed or renamed. Choose a listed one.
- Settings did not save: select **Save Preferences** and look for "Preferences saved."

## Related

- [Let a committee run its own agendas](let-a-committee-run-its-agendas.md)
- [Build an agenda and packet](build-an-agenda.md)
- [Publish a meeting agenda](publish-agenda.md)
