# WCAG checks

These test each WCAG 2.2 Level A and AA criterion in a real browser. The report says which ones are tested so far.

| File | What it holds |
|---|---|
| `states.js` | Every page and dialog the checks open. A test fails when a menu leads to a page that is not listed. |
| `checks.js` | The checks. Each problem names its criterion. |
| `content.js` | Checks of what a page says and how it looks: contrast, reading order, labels, languages. |
| `actions.js` | Checks that press, point and type. Nothing they do reaches the server. |
| `tasks.js` | Whole tasks, such as signing in. |
| `judge.js` | Gathers what only a reader can judge, such as whether a link says where it goes. |
| `answers.json` | The AI judge's answers. A test run looks them up and asks nobody. |
| `exam.js` | Examples with known answers, mixed in with what the judge reads. |
| `faults.js` | Small pages with one planted fault each. Every criterion a check covers needs at least one. |
| `criteria.json` | The 55 criteria, and the ways each one `needs` to be tested: `page`, `judge` or `screen reader`. |

```bash
cd e2e && npx playwright test --project wcag --workers 4
python3 ../scripts/generate_a11y_evidence.py --out ../artifacts/a11y    # writes WCAG_RESULTS.md; needs Python 3.11
```

Add `--publish` before a release, after a full run and a full VoiceOver run. It saves the results that ship with DocketHall
and appear on a city's accessibility statement, and it writes the tables in `docs/ACCESSIBILITY_STATEMENT.md`. A criterion
that did not pass needs a `failure` in `criteria.json`: what that means for a person using the site, and any way around it.

Words that nobody has judged yet do not fail a test. The report then says "Partly tested" and the `judge-*.json` files in
the results list them under `items`. Give them to an AI agent that has not seen this folder, together with the examples in
`exam.js`, and add its answers to `answers.json`. Use the sample data only (`POST /api/backup/seed-demo` on an empty
database, then `sample.sql`), so that no city's data gets into this repository.

CI runs these after each merge into `main` or a `release/*` branch, not on pull requests. A failure on `main` opens an
issue. To check a branch before merging it, run `gh workflow run ci.yml --ref <branch>`.

A criterion passes only when every page is clean and every fault planted for it was caught. With no evidence it is "Not tested".

## PDFs

`pdf_criteria.json` says how each criterion is tested for the PDFs DocketHall makes, or why it does not apply, and which
samples are of which kind. A criterion passes for a kind only when every way it `needs` was used. Only the scripts run
here, so one that also needs a reader, VoiceOver or a person is "Not tested". Publish before a release:

```bash
mkdir -p artifacts
./scripts/test-docker.sh tests/features/documents/test_every_kind_of_generated_pdf.py -n 0 --basetemp=artifacts/pdftmp
python3 scripts/generate_a11y_evidence.py --pdf-samples artifacts/pdftmp/test_every_form_of_every_pdf_i0 --publish
```

The last command needs the API's requirements installed. A new kind of PDF needs a line in `pdf_criteria.json`.

## VoiceOver

Three criteria also need a screen reader: 2.4.1 (skip link), 4.1.2 (names, roles and states) and 4.1.3 (status messages).
The tests in `e2e/voiceover` press the keys in Safari's engine and listen to what VoiceOver says.

VoiceOver cannot run in CI. Run the tests on an Apple silicon Mac, in a virtual machine, against a throwaway copy of DocketHall:

```bash
VOICEOVER_APP_PORT=8123 e2e/voiceover/run-in-vm.sh             # every test; saves e2e/voiceover/results.json
VOICEOVER_APP_PORT=8123 e2e/voiceover/run-in-vm.sh specs/11    # some of them; does not change that file
```

The top of the script says how to set it up. Never turn VoiceOver on for this on your own Mac.

| File | What it holds |
|---|---|
| `listening.js` | The checks. Each problem names its criterion and says what was heard. |
| `specs/01-planted-faults.spec.js` | Small pages with one planted fault each, and one page with none. |
| `specs/10` to `12` | Residents' tasks, the skip link, and controls on public and staff pages. |
| `results.json` | The last full run. The report reads it. Never edit it by hand. |

- What VoiceOver should say but does not is saved as a problem, and the test fails.
- A test that did not run counts as not tested.
- The report says when VoiceOver was used, on which macOS version and at which commit. Commit your changes first, build the copy from that commit, then run the tests. Otherwise the report says "plus uncommitted changes".
- Run them again before a release, and after changing a page's controls, skip link or messages.
- Windows screen readers, such as NVDA and JAWS, are not tested.
