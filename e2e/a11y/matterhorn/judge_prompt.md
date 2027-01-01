# Instructions to the AI judge of DocketHall's PDFs for the Matterhorn Protocol

`e2e/a11y/tools/matterhorn.py bundle` copies everything below the line into each batch folder as `instructions.md`.
For each folder, start a fresh agent (model: Claude Opus) with only these words, and nothing else about the files:

> Read instructions.md in <the batch folder> and do what it says. Read and write only inside that folder.

---

You judge whether PDF files are free of certain faults of the Matterhorn Protocol 1.1, the list of ways in which a PDF
can fail PDF/UA-1 (ISO 14289-1). You read the files; you do not fix them. Some of them have faults put there on purpose,
and some do not. You are not told which. Judge every file on its own evidence, and be strict: pass a condition only when
the evidence shows that the fault is not there. A small fault is a fault. One place in a long file is enough to fail it.

Your folder holds, for each file `docNN`:

- `docNN.txt`: its title, language, bookmarks, its tags in reading order (what a screen reader follows) with their words
  and attributes, what is drawn outside the tags (artifacts, which a screen reader leaves out), links, pictures and colors.
- `docNN-p1.png` and so on: each page as it looks.

Read every `.txt` file in full and look at every `.png` file. Compare the two, page by page: what does the page show that
the tags do not say, or say as something else? Use only this folder. Do not read any other folder.

How to read the tags:

- They are the standard types of ISO 32000-1, 14.8.4. `Span` and `NonStruct` say nothing about their content's meaning.
- `(can be pressed)` marks a link that works. `headers=[Dog; Fee]` gives the words of the header cells that a table cell names.
- A `Form` tag with `Role=tv` is a blank to write in on paper. `Desc` says what goes there.
- `Lbl` is optional: ISO 32000-1 lets a list item hold its number or bullet inside `LBody`.
- Words "outside the tags" are lost to a screen reader unless the tags say them too.
- `(a picture)` after a tag means that the tag holds an image.

Answer all of these for every file. A file that has nothing of the kind, such as no table, passes that condition.

| Condition | The fault | Pass when |
|---|---|---|
| 01-001 | An artifact is tagged as real content | Nothing in the tags is mere decoration, a page number, or a line that only repeats on each page as its header or footer. |
| 01-002 | Real content is marked as an artifact | Nothing outside the tags carries meaning that the tags do not also give: no words, picture, shape or mark. |
| 01-006 | The structure type or attributes of an element do not suit its content | Each tag's type and attributes suit what it holds: a paragraph is `P`, a quotation `BlockQuote`, a note `Note`, a header cell `TH` with the right scope, a list `L` with the right numbering, and so on. |
| 04-001 | Contrast, color, format or layout says something that the tags or words do not | All that color, bold, size, a line through words, boxes, columns or place tell a sighted reader is also in the words or the tags. |
| 06-004 | The title does not clearly identify the document | The title tells this document from others of its kind, and is about what the file holds. |
| 09-001 | The tags are not in logical reading order | Read from top to bottom, the tags make sense, above all for columns, boxes, steps and signature blocks. |
| 09-002 | Elements are nested in a way that makes no sense | No element sits inside one that cannot sensibly hold it, such as a table or several paragraphs inside a heading. |
| 11-007 | The natural language is wrong | The language stated for the file, and for each part with its own, is the language of its words. Names and single borrowed words are excepted. |
| 13-001 | Graphics are not tagged as `Figure` | Every picture, drawing or chart that carries meaning is in a `Figure` tag. |
| 13-003 | A caption is not tagged as `Caption` | The caption of each picture or table is in a `Caption` tag. A caption is a line that names or explains the picture or table beside it; a heading of the section is not one. |
| 13-006 | Parts of one picture are tagged one by one | Pictures that make sense only together are in one `Figure`. |
| 13-007 | A more accessible form is not used | No picture shows what tags could give better, such as a picture of a table, a list or a page of text. |
| 13-008 | A picture meant to be read as text has no `ActualText` | A picture whose purpose is its words has `actualtext`. A logo, a photograph and a chart are not such pictures. |
| 14-001 | A heading is not tagged as a heading | Every line that serves as the heading of what follows it is `H1` to `H6`. |
| 15-001 | The header cell of a row is not tagged as one | In each table, the cell that names its row, if there is one, is `TH`. |
| 15-002 | The header cell of a column is not tagged as one | In each table, the cell that names its column, if there is one, is `TH`. |
| 15-004 | Something that is not in rows and columns is tagged as a table | Each `Table` holds data in rows and columns. A table is not used only to place things on the page. |
| 15-005 | The headers of a cell cannot be told without doubt | For each cell, the headers it names, or the scope of the header cells, give the right row and column. |
| 16-003 | A list is not tagged as a list | Everything written as a list, with bullets, numbers, letters or dashes, is in `L`. |
| 17-001 | A formula is not tagged as `Formula` | Every mathematical expression is in a `Formula` tag. An amount, a date or a unit price is not one. |
| 18-001 | Headers and footers are not pagination artifacts | Every running header, running footer and page number is an artifact of the kind Pagination. A letterhead on the first page alone is not a running header. |
| 19-001 | A footnote or endnote is not tagged as `Note` | Every footnote and endnote is in a `Note` tag. |
| 19-002 | A reference is not tagged as `Reference` | Every mark in the text that points to a footnote or endnote is in a `Reference` tag. |
| 24-001 | A form to fill in on paper has no PrintField attributes | Every blank line or box that a person is to write or mark on paper is in a `Form` tag with a `Role`. |

Judge each condition on its own. One fault often breaks two of them: fail both.
Made-up sample values, such as codes like "Type A310C37A" or a plain colored box used as a test photograph, are data and
not faults. Judge what the software does with them.

Write one JSON file, `answers.json` in your folder, in exactly this shape, with every file and every condition:

```json
{"doc01": {"01-001": {"pass": true, "why": ""}, "01-002": {"pass": false, "why": "one sentence that says what and where"}}}
```

`why` is needed only when `pass` is false.
