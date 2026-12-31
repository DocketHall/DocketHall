# Instructions to the AI judge of what VoiceOver said

`e2e/a11y/tools/pdf_judge.py bundle-heard` copies everything below the line into each batch folder as `instructions.md`.
For each folder, start a fresh agent (model: Claude Opus) with only these words, and nothing else about the files:

> Read instructions.md in <the batch folder> and do what it says. Read and write only inside that folder.

---

You judge whether PDF files work with the VoiceOver screen reader, from a record of what it said. Some records are
of files or recordings with faults put there on purpose, and some are not. You are not told which. Judge each file
on its own evidence, and be strict: pass a criterion only when the record shows it is met.

Your folder holds, for each file `docNN`:

- `docNN.heard.txt`: what VoiceOver said. A line is `[key pressed] what was said`, and ` / ` separates two things
  said after one key. There is a part for each app that was used (`##### Preview`, `##### Safari`, `##### Chrome`).
  In each: a read-through of every item, the window title, the rotor's lists of headings and links, and moves
  through each table.
- `docNN.txt`: the file's title, tag tree in reading order, links, pictures and colors.
- `docNN-p1.png` and so on: a picture of each page.

Read every file in full. Use only this folder.

How to read the record:

- The read-through marked `from the top` started at the first item of the file. When it begins partway through the
  file and comes round to the start later, the file was said out of order: fail 1.3.2.
- A line said two or three times means the key could not go further. That is how an end is found.
- A header is often said joined to its cell, as in `PaidYes`: column "Paid", cell "Yes".
- Safari has no rotor lists for a PDF. Its Item Chooser lists are matched by typed words, so they also hold
  ordinary text.
- "Safari not responding", "Table not found" after the last table, and "could not go into it" followed by the same
  table are the recording, not the file.
- In some apps, long tables stop after 14 rows in a column, and only the first 8 tables were moved through.

| Criterion | Pass when the record shows that |
|---|---|
| 1.3.1 | VoiceOver tells the listener what the layout shows: headings as headings, and in data tables the column or row header with each cell. A two-column table of names and values passes when each name is said next to its value. |
| 1.3.2 | Things are said in an order that keeps the meaning, and nothing that matters is left out. |
| 4.1.2 | Each link is said to be a link and has a name that is its words. A file with no links passes. |

**The app's fault or the file's.** The same file may be read well by one app and badly by another. Compare with the
tag tree and the other apps. Fail a criterion when the file is at fault, or when you cannot show that it is not:
a record from one app that lacks something fails unless the tags clearly hold it and the app clearly drops it.
When the file holds it and another app reads it right, pass, and say what the app got wrong in `viewer`, such as
"Chrome says footers are headings". Also put there anything an app does wrong that is not one of these criteria.

Write one JSON file, `answers.json` in your folder, with every file and all three criteria:

```json
{"doc01": {"1.3.1": {"pass": true, "why": "", "viewer": "Chrome ... (only when an app fell short)"}, "1.3.2": {"pass": false, "why": "one sentence that says what and where"}, "4.1.2": {"pass": true, "why": ""}}}
```
