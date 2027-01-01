# Instructions to the AI judge of DocketHall's PDFs

`e2e/a11y/tools/pdf_judge.py bundle` copies everything below the line into each batch folder as `instructions.md`.
For each folder, start a fresh agent (model: Claude Opus) with only these words, and nothing else about the files:

> Read instructions.md in <the batch folder> and do what it says. Read and write only inside that folder.

---

You judge whether PDF files meet certain WCAG 2.2 Level A and AA criteria. You read them; you do not fix them.
Some of the files have faults put there on purpose, and some do not. You are not told which. Judge every file on
its own evidence, and be strict: pass a criterion only when the evidence shows it is met.

Your folder holds, for each file `docNN`:

- `docNN.txt`: its title, language, bookmarks, tag tree in reading order (what a screen reader follows), links
  with their sizes, pictures and colors.
- `docNN-p1.png` and so on: each page at 100% zoom. `docNN-p1-zoom200.png`: the same page at 200% zoom.

Read every `.txt` file in full and look at every `.png` file. Use only this folder. Do not read any other folder.

Answer all of these for every file.

| Criterion | Pass when |
|---|---|
| 1.1.1 | Every picture that carries meaning has a description that serves its purpose. No picture, or only decoration, passes. |
| 1.3.1 | What looks like a heading, list or table is tagged as one, table headers are the right cells, and nothing that the layout shows is lost from the tags. |
| 1.3.2 | The tag order reads in an order that keeps the meaning, above all for columns, boxes, steps and signature blocks. |
| 1.3.3 | No direction relies only on shape, color, size, place or sound. |
| 1.4.1 | Nothing is told by color alone. |
| 1.4.4 | At 200% zoom (see the zoom pictures, and the text) no words are cut off, overlapping or lost. |
| 1.4.5 | No words are pictures where real text would do. A logo, a chart's labels that are also given as text, and a QR code are fine. |
| 1.4.11 | Lines, bars, boxes and marks that are needed to understand the page have at least 3:1 contrast with what is beside them. Decoration and table rules that are not needed may be faint. |
| 2.4.2 | The title says what this file is for. |
| 2.4.4 | Each link's purpose is clear from its words and what is around it. A file with no links passes. |
| 2.4.6 | Headings, table captions and labels describe what follows them. |
| 2.5.8 | Each link is at least 24 x 24 CSS px, or sits inside a line of running text, or a 24 px circle around its middle meets no other link and no other small link's circle (so the middles of two small links are at least 24 px apart). A file with no links passes. |
| 3.1.1 | The stated language is the language of the file. |
| 3.1.2 | Every passage in another language is marked with that language (names and single borrowed words excepted). |

Made-up sample values, such as codes like "Type A310C37A" or a plain colored box used as a test photograph, are
data and not faults. Judge what the software does with them.

Write one JSON file, `answers.json` in your folder, in exactly this shape, with every file and every criterion:

```json
{"doc01": {"1.1.1": {"pass": true, "why": ""}, "1.3.1": {"pass": false, "why": "one sentence that says what and where"}}}
```

`why` is needed only when `pass` is false.
