# Running every WCAG test

One command tests the web pages and the PDFs that DocketHall makes against each WCAG 2.2 Level A and AA criterion, and
writes the results:

```bash
scripts/wcag-run.sh all              # or web, or pdf
```

Run the same command again to go on where it stopped. It uses a throwaway copy of DocketHall with made-up data, on port
8123 and on this computer only. It never uses port 8080 or a city's data. Commit your changes first, because the
results name the commit they came from.

## When

- **Before each release.** It is a step of [Making a release](../../docs/RELEASE_PROCESS.md#making-a-release).
- After a change to pages, controls, messages or colors: `scripts/wcag-run.sh web`.
- After a change to how a PDF looks or reads, or a new kind of PDF: `scripts/wcag-run.sh pdf`.
- With `--fresh`, when the judge's model, macOS, Safari or Chrome changes, or after a change that only moves or recolors
  things in a PDF. Without it, a PDF whose words, tags and colors are the same keeps its answers.

**What CI covers already.** Every pull request: a sample of each kind of PDF is made and checked by the scripts and
veraPDF. Each merge into `main` or a `release/*` branch: every page is checked in a browser, with the saved answers of the
AI judge. CI has no AI judge and no VoiceOver. New words do not fail it, and it does not say when a recording is old.

**Full non-AI suite on `main` (`.github/workflows/wcag-suite.yml`).** On pushes to `main` and via manual
`workflow_dispatch` (inputs `part`: `all` | `web` | `pdf`, and `fresh`: `true` | `false`), GitHub Actions runs the
non-AI Linux and macOS checks (browser WCAG, PDF samples, layout/reflow, Chromium/Firefox keyboard matrix, Matterhorn
checks, and—on macOS runners with SIP disabled—VoiceOver and Preview/Safari keyboard checks) and exports three separate
artifacts to keep blind judging separate from answer keys:

1. `a11y-judge-batches` — only `*/batch*/` folders and `JUDGE_README.md` (never `key.json`).
2. `a11y-scoring-bundle` — `key.json` files, raw outputs, `commit.txt`, and `manifest.json`.
3. `a11y-non-ai-results` — updated `voiceover-results.json`, `heard/`, `pdf_keyboard_answers.json`, and `WCAG_RESULTS.md`.

Download the artifacts, judge each pending batch folder in a fresh session (writing `answers.json` inside each
`batch*` folder), then import and score locally:

```bash
scripts/wcag-import-ci.sh <downloaded-artifacts-dir>
scripts/wcag-run.sh all --check
```

## May this commit be released?

```bash
scripts/wcag-run.sh all --check
```

This reads the saved results only. It takes seconds, and needs git and Python 3.11 or newer. It ends with 0 only when:

- every criterion passed or does not apply, for the web pages and for every kind of PDF;
- so did every condition of the Matterhorn Protocol 1.1, for every kind of PDF (with `pdf` and `all`);
- nothing under test has changed since the run that made the results, and nobody changed the answers after it;
- there are no uncommitted changes.

Otherwise it lists what fails or is out of date. A run saves a hash of the files it tested, of its answers and of its
recordings in `release_record.json`. The patterns are at the top of `scripts/wcag_gate.py`. The check is strict: any
change under `api/` or `web/` makes the results out of date, even one that no page shows. The next run then finds out
what really changed, and judges and records only that.

## The steps

`scripts/wcag-run.sh all --list` prints them. Each is one file, `scripts/wcag-step-<web or pdf>-<number>-<name>.sh`.

These times were measured on 2026-12-25, unless they are called estimates.

| Step | How long | What is used again |
|---|---|---|
| `web-10-browser` | 13 to 19 minutes for 430 tests | Nothing: every page is checked |
| `web-20-judge` | 18 seconds for 22 new items. About 10 minutes for all 2,200 (estimate) | Answers for words that did not change |
| `web-30-voiceover` | 34 minutes for 42 tests | The whole run, when nothing in `api/`, `web/` or `e2e/voiceover/` changed. Otherwise all of it runs |
| `web-90-publish` | Seconds | |
| `pdf-10-samples` | 1 to 2 minutes; 7 on a busy Mac | Nothing: every sample is made and checked |
| `pdf-20-judge` | 2 to 3 minutes for up to 14 samples; about 5 for all 41 (estimate) | Answers for samples that did not change |
| `pdf-30-voiceover` | 15 minutes for one that is heard in three apps. About 5 hours for all 41 (estimate) | Recordings of samples that did not change |
| `pdf-40-heard` | 1 minute for one sample; about 5 for all (estimate) | Answers for samples that did not change |
| `pdf-50-layout` | 2 minutes | Nothing: every sample is turned and reflowed |
| `pdf-60-reflow-judge` | Under a minute for one sample; about 3 for all (estimate) | Answers for samples that did not change |
| `pdf-70-keyboard` | About 90 minutes | Nothing: every sample is tried |
| `pdf-80-keyboard-mac` | About 10 minutes (estimate) | Nothing |
| `pdf-85-matterhorn` | 1 minute, and about 10 more when every sample is judged (estimate) | The judge's answers for samples that did not change |
| `pdf-90-publish` | 10 seconds | |

A full run, with `--fresh`, takes about 6 and a half hours (estimate), most of it the recording of the PDFs. A run before a
release with a few changed pages and no changed PDF takes about 1 hour (estimate), more than half of it VoiceOver on the
web pages. The recordings are estimated from an earlier run by hand. `$WCAG_WORK/times.txt` keeps how
long each step took.

Useful options, for any part:

| Option | What it does |
|---|---|
| `--dry-run` | Shows what each step would do, and what is missing for it |
| `--only web-20-judge` | Runs one step. The steps before it must be done |
| `--no-ai` | Stops at each AI step and leaves the folders for a person or another agent. See below |
| `--again "memo.pdf"` | Judges, and records, these again. For a web answer, its number in `answers.json` |
| `--fresh` | Uses no saved answer or recording. Give it again each time you go on with that run |

The results are in `WCAG_RESULTS.md` and `PDF_WCAG_RESULTS.md` in `$WCAG_WORK/report`. The run also changes the results the
site shows, `matterhorn/RESULTS.md`, the tables in `docs/ACCESSIBILITY_STATEMENT.md`, and the saved answers and recordings. Read them, commit
them, and run `--check`.

## What you need

- Docker, Node.js, Python 3.11 or newer, and `caffeinate`, which a Mac has.
- [Claude Code](https://claude.com/claude-code), signed in, for the AI judges. Or use `--no-ai`.
- An Apple silicon Mac with the virtual machine of [`PDF_TESTING.md`, step 4](PDF_TESTING.md#4-record-voiceover), for VoiceOver.

What is missing is said before anything starts. These settings are optional:

| Setting | Default | |
|---|---|---|
| `WCAG_WORK` | `~/wcag-testing` | The work folder. In your home folder, because Docker on a Mac cannot see `/tmp` |
| `WCAG_PORT` | `8123` | The port of the throwaway copy |
| `WCAG_JUDGE_MODEL` | `claude-opus-5-6` | The judge, by the model's full id. The results name it |
| `WCAG_JUDGE_JOBS` | `3` | How many judges run at once |
| `TART`, `TART_HOME`, `VOICEOVER_VM` | `tart`, Tart's own, `voiceover` | The virtual machine |

## The AI judges

A judge decides what no script can, such as whether a link says where it goes. `scripts/wcag_judges.py` starts each one
through Claude Code without a screen (`claude -p`), and says first how many. A judge:

- **is new.** It has no memory, no settings and no part of another conversation;
- **sees only its own folder.** It can read and write files there and nothing else. It has no shell and no web;
- **is tested itself.** Among the real items are examples with a planted fault, and it is not told which. Its answers for a
  criterion count only when it caught every fault planted for that criterion. Otherwise a new judge is needed: run the
  command again. If a second judge misses the same fault, stop: the instructions or the item need work.

The answers for the web are in `answers.json`, and each round, with the judge and how it did on the examples, in
`judges.json`. Those for the PDFs are both in `pdf_answers.json`. A judge is not asked again about what it answered already.

**When a judge says no,** the run stops there. Read why. Mostly the page or PDF is at fault: fix it. If the judge is wrong, use `--again` with
that item and say why in the commit. Never edit an answer: `--check` notices.

**Without Claude Code,** `--no-ai` stops with the folders ready and prints the words to give a new agent or a person for
each. When every folder has its `answers.json`, run the command again with `WCAG_JUDGED_BY="<who judged>"`. If a file cannot be used,
the run says why: delete it, and have that folder judged again.

## Adding a step

Add a file `scripts/wcag-step-<web or pdf>-<number>-<name>.sh`, and make it executable. The number gives its place: before
`90`, which publishes. No other file lists the steps.

```bash
#!/usr/bin/env bash
# does: Uses every PDF by keyboard alone
# needs: docker node
# time: 10 minutes (estimate)
source scripts/wcag-lib.sh
run node e2e/pdf-keys/run.js "$WCAG_WORK/samples"
```

- Add `# code: <part>` when the step's results are a part of their own in `scripts/wcag_gate.py`, as `matterhorn` is.
- `needs` may hold `docker`, `node`, `claude` and `vm`.
- Start each command that does something with `run`, so that `--dry-run` only shows it.
- End with an error when a criterion was not fully tested. The run then stops, and goes on from that step next time.
- Files of results that the step saves in the repository go under `evidence` in `scripts/wcag_gate.py`. If the step reads files
  that no pattern under `code` covers, add those there.
- `judge_round` in `scripts/wcag-lib.sh` does a round with AI judges.
