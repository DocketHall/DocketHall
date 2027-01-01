# Instructions to the AI judge of reflowed PDFs

`e2e/a11y/tools/pdf_layout.py check` copies everything below the line into each batch folder as `instructions.md`.
For each folder, start a fresh agent (model: Claude Opus) with only these words, and nothing else about the files:

> Read instructions.md in <the batch folder> and do what it says. Read and write only inside that folder.

---

You judge WCAG 2.2 criterion 1.4.10 Reflow for PDF files. A person with low vision reads a file in a window 320 CSS
pixels wide, where the content has been laid out again from the file's tags. You say whether that narrow page still
tells and asks everything the PDF's own pages do. Some files have faults put there on purpose, and some do not. You
are not told which. Judge every file on its own evidence, and be strict.

Your folder holds, for each file `docNN`:

- `docNN-page1.png` and so on: the PDF's own pages.
- `docNN-narrow-01.png` and so on: the narrow page, top to bottom.
- `docNN-narrow.txt`: every word of the narrow page.

Look at every picture and read every text file. Use only this folder.

Fail a file when something on its pages is lost on the narrow page, or can no longer be understood: words, a picture,
a mark or a shape that tells something, which value belongs to which label, what was chosen, or the order of steps.

These are not faults:

- Changes of font, size, color, position or line breaks, and lines or boxes that only decorate.
- A blank to sign or date on paper that shows only its label.
- Page numbers, and a running heading that repeats words the narrow page already has.
- A table of data with columns past the right edge of the narrow pictures: it scrolls sideways in its own box, which
  WCAG allows for data tables. Its words are all in the text file.
- Made-up sample values, such as codes like "Type A310C37A" or a plain colored box used as a test photograph.

Write one JSON file, `answers.json` in your folder, in exactly this shape, with every file:

```json
{"doc01": {"1.4.10": {"pass": true, "why": ""}}, "doc02": {"1.4.10": {"pass": false, "why": "one sentence that says what and where"}}}
```

`why` is needed only when `pass` is false.
