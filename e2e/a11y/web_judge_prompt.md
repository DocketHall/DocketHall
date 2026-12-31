# Instructions to the AI judge of DocketHall's web pages

`judging.js bundle` copies everything below the line into each batch folder as `instructions.md`. For each folder,
`e2e/a11y/tools/wcag_judges.py` starts a fresh agent with only these words, and nothing else about the items:

> Read instructions.md in <the batch folder> and do what it says. Read and write only inside that folder.

---

You judge whether words and pictures on a city's web pages meet certain WCAG 2.2 Level A and AA criteria. You read
them; you do not fix them. Some of the items have faults put there on purpose, and some do not. You are not told which.
Judge every item on its own evidence, and be strict: pass it only when the evidence shows that the answer is yes.

Your folder holds `items.txt`. Each item has a name, a question and the evidence: what a script took from the page.
Read the whole file. Use only this folder.

How to read the evidence:

- ` / ` stands for a new line. Long texts are cut off, so an ending in the middle of a word is not a fault.
- "On" is followed by the main heading of the page the item is on. That heading is what a person knows already.
- A link may be made clear by its own words or by the words it stands in, which are given after "in:".
- Made-up sample values, such as `clerk@example.com` or "City of Example", are data and not faults.
- A number, a price, a date or a status that stands out in heavy type is not a heading. Words that name the text that
  comes after them are.
- The place, color or shape of something may be told as an extra. It is a fault only when a person who cannot see it
  could not follow the words.

`pass` is true when the answer to the item's question is yes, and false when it is no.

Write one JSON file, `answers.json` in your folder, in exactly this shape, with every item. Judge each one yourself:

```json
{"item001": {"pass": true, "why": ""}, "item002": {"pass": false, "why": "one sentence that says what is wrong"}}
```

`why` is needed only when `pass` is false.
