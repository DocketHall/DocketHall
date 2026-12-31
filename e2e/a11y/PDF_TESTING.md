# How DocketHall's PDFs are tested

No person checks these PDFs. Scripts check them, an AI model judges their pages and tags, and the same model judges
what the VoiceOver screen reader said, which is recorded. The results go on each city's accessibility statement, which
says exactly that.

Which way each WCAG criterion is tested is in [`pdf_criteria.json`](pdf_criteria.json). A criterion passes only when
every way it `needs` was used, on every sample of every kind of PDF, and found no fault. All data is made up. Never use
a city's data here.

**`e2e/a11y/tools/wcag-run.sh pdf` does all the steps below**, and judges and records only the samples that changed. See
[`RUNNING.md`](RUNNING.md). This page says what each step does, and how to do one by hand.

## What you need

- Docker, and the API's test image: run `./scripts/test-docker.sh tests/rules/test_pdf_accessibility_report.py` once
  to build it (`dockethall-api-test:latest`). Build it again when `api/requirements*.txt` changes.
- A work folder outside the repository, under your home folder. Docker on a Mac cannot see files under `/tmp`.
- For VoiceOver: an Apple silicon Mac with the virtual machine described under [VoiceOver](#4-record-voiceover).

You also need a running Docker daemon, network access for the `postgres` and veraPDF images, and `python3`. An old test
image is used without a warning, so build it again after a change to the requirements.

Every step covers every kind of PDF: there is no way to do one kind alone, and saving a judge's answers replaces all
the answers saved for that way of testing.

The commands below are run from the repository's top folder, with:

```bash
export WORK="$HOME/pdf-testing"
mkdir -p "$WORK"
```

## 1. Make the samples and run veraPDF

```bash
e2e/a11y/tools/make-pdf-samples.sh "$WORK/samples"
```

This writes every kind of PDF that DocketHall makes, from made-up data, and checks each one against PDF/UA-1 with the
version of veraPDF that CI uses. After the test summary, every line from veraPDF must say `PASS`. A new kind of PDF also needs a line under `kinds` in
`pdf_criteria.json`.

## 2. Script checks and their planted faults

The script checks are in `tests/support/pdf_structure.py` and `e2e/a11y/tools/validate_pdf_ua_tree.py`. They measure
contrast, reading order, headings, table headers, link words, the room around links, titles, language, picture
descriptions and form fields. CI runs them on the samples (`tests/features/documents/test_every_kind_of_generated_pdf.py`),
with planted faults in `tests/features/documents/test_pdf_structure_checks.py`.

The report (step 6) runs them again, and has no command of its own for this. First it gives each check a small PDF with one fault in it (`planted_faults` in
`e2e/a11y/tools/pdf_a11y_results.py`), and stops if a check misses its fault.

## 3. The AI judge reads the samples

```bash
e2e/a11y/tools/pdf-in-docker.sh "$WORK" pdf_judge.py bundle /work/samples /work/bundle --batches 3
```

(`/work` is how the container sees `$WORK`. Empty `$WORK/bundle` before a second run.)

For each sample this writes a text file (title, language, bookmarks, tag tree in reading order, links and their
sizes, pictures, colors) and a picture of each page at 100% and 200% zoom. Among them it mixes the files of
`e2e/a11y/tools/pdf_judge_exam.py`: for each criterion, at least one file with a fault only a reader can find, and a good
one. The files are named `doc01`, `doc02` and so on, so that nothing tells them apart. `bundle/key.json` says which is
which. Every batch gets the whole exam.

Then, for each `bundle/batchN` folder, start a new AI agent that has not seen this repository or the key.

- **Model:** Claude Opus. The one used for the saved results is named in `pdf_answers.json`.
- **Words to give it, and nothing more:**
  `Read instructions.md in <full path of the batch folder> and do what it says. Read and write only inside that folder.`
- **Instructions:** `bundle` copies them into the folder from [`pdf_judge_prompt.md`](pdf_judge_prompt.md).

In Claude Code, ask for one subagent per batch with those words. Do not let the agent that runs these steps answer
itself. Each judge writes `answers.json` in its folder. Then:

```bash
e2e/a11y/tools/pdf-in-docker.sh "$WORK" pdf_judge.py score /work/bundle --judge "Claude Opus 5.6" --date "$(date +%F)"
```

`score` replaces the whole saved round. When no answer counts, it saves nothing.

**The pass rule.** A judge's answers for a criterion are kept only when it failed every faulty file planted for that
criterion. Otherwise they are dropped, and the criterion stays "Not tested" for those samples. A good file that a
judge failed is printed and recorded, but does not drop anything. A sample fails a criterion when its judge said so.
Read each failure before you act on it: fix the PDF, or if the judge is wrong, say why and judge that sample again
with a new agent. Never edit an answer.

When a judge misses a planted fault, move that batch's `answers.json` out of the folder, give the same folder and words
to a new agent, and score again. Say in the commit message that a judge was dropped, and what it missed. If a second
judge misses the same fault, stop: the instructions or the record need work, and the criterion stays "Not tested".

The answers are saved in `e2e/a11y/pdf_answers.json`, with who judged, when, and how the judge did on the planted
files. Each answer is tied to a fingerprint of what the sample says (its words, tags and colors, without numbers,
codes and line breaks). A sample that changed has no answer until it is judged again.

## 4. Record VoiceOver

VoiceOver cannot run in CI, and it must never be turned on on your own Mac for this. It runs in a virtual machine,
and a silent voice writes down the words it is sent. Nobody listens.

### Set up the machine, once

1. An Apple silicon Mac with [Tart](https://tart.run). macOS runs at most two virtual machines at once.
2. `tart clone ghcr.io/cirruslabs/macos-tahoe-base:latest voiceover` (a 27 GB download). That image has System
   Integrity Protection off, which the silent voice needs. Turn it off nowhere else.
3. Run `e2e/voiceover/run-in-vm.sh specs/00` once. It starts the machine and installs Node, Guidepup, WebKit and the
   voice. That one test needs no copy of DocketHall.
4. Install Chrome for Testing in the machine:
   `tart exec voiceover /bin/zsh -lc 'cd ~/voiceover && npx playwright install chromium'`

If `tart` is not on your PATH, set `TART` to the program, and `TART_HOME` to the folder that holds its machines.
The saved recording was made with macOS 26.6.2, Safari 26.6.2, Preview 11.0, Node 24.23.0, Guidepup 0.41.1 and
Chrome for Testing (chromium-1260), with VoiceOver's default settings.

### Record

```bash
"${TART:-tart}" run voiceover --no-graphics --no-audio &            # unless it is running
caffeinate -is e2e/voiceover/pdf/record.sh "$WORK/samples" "$WORK/recording"
```

The script waits for the machine to start. It copies the samples into `$WORK/recording/samples`, and it stops with
a list if any file's notes are not complete. It takes about five hours. Run it again to pick up where it stopped. A second machine can take part of the work:
name it in `VOICEOVER_VM` and give `run-pdf-in-vm.sh` the files. One file, or single keys:

```bash
e2e/voiceover/run-pdf-in-vm.sh Preview read+title+lists+tables /tmp/try "$WORK/samples/memo.pdf"
e2e/voiceover/run-pdf-in-vm.sh Safari 'do:next*3,in,h' /tmp/try "$WORK/samples/memo.pdf"
```

To record only the files that changed, keep the recording folder. Make a folder that holds its `samples/` with the
changed files copied over them, delete those files' notes, and run the script on that folder. The report shows
the kinds of the changed files as "Not tested" until then.

```bash
mkdir -p "$WORK/again" && cp "$WORK/recording/samples/"*.pdf "$WORK/again/"
cp "$WORK/samples/memo.pdf" "$WORK/again/"
rm -f "$WORK/recording/"{preview,safari,chrome,chrome/table-moves}/memo.txt
caffeinate -is e2e/voiceover/pdf/record.sh "$WORK/again" "$WORK/recording"
```

Then do all of step 5 again.

Keep the whole recording folder: the judge is shown the very files VoiceOver read, from its `samples/`. Running
step 1 again does not change them.

### Known traps

| What happens | What to do |
|---|---|
| The first file after the machine starts says `Preview is not responding` | Delete its notes and record it again |
| `Safari not responding` near the end of a file | The machine is slow after keys pressed past the last item. Record again only if words are missing |
| Safari's rotor offers no headings or links for a PDF | The script narrows the Item Chooser (VO-I) with a word. It also matches ordinary text |
| Chrome's "next table" finds nothing, or stays in the first table | Use the `chrometables` part, whose notes go to `chrome/table-moves/`. The `table moves` part misses tables in Chrome |
| Chrome finds no heading in a file, so the read-through does not start | Record it with single keys (`do:`) from a picture, into `chrome/code_section-retry/` |
| Chrome shows "Restore pages?", Preview reopens at the last page, Safari piles up tabs | The script makes a new Chrome profile and a new copy of the file, and deletes Safari's saved tabs, in the machine only |
| Lines that only say "You are currently on ..." | VoiceOver's hints. They are dropped in the next step |

## 5. The AI judge reads what VoiceOver said

```bash
python3 e2e/a11y/tools/pdf_heard_words.py "$WORK/recording" e2e/voiceover/pdf/heard
e2e/a11y/tools/pdf-in-docker.sh "$WORK" pdf_judge.py bundle-heard /work/recording /work/heard-bundle
```

The first command puts what every app said about one sample into one file, without the hints. Those files are kept in
the repository: they are the evidence. Always run the first command on the same recording as the second. A sample
that has changed since it was recorded gets no result in step 6, and shows "Not tested".

VoiceOver cannot be made to misread on demand, so the planted faults here are altered copies of real recordings:
cells without their header names, headings not said as headings, passages out of order, links not said as links, and
links without names (`PLANTED` in `e2e/a11y/tools/pdf_judge_heard.py`). No batch holds both a recording and its altered copy.
When you add a sample that a planted fault is made from, or rename one, change `PLANTED`.

Run three new judges as in step 3, with the same words, on `heard-bundle/batch1` to `batch3`. Their instructions come
from [`pdf_heard_prompt.md`](pdf_heard_prompt.md). Then:

```bash
e2e/a11y/tools/pdf-in-docker.sh "$WORK" pdf_judge.py score /work/heard-bundle --judge "Claude Opus 5.6" --date "$(date +%F)" \
  --heard "VoiceOver on macOS 26.6.2 (all 41 samples in Preview, and 12 of them in Safari and Chrome for Testing too)"
```

The pass rule is the same as in step 3. A criterion fails when the file is at fault. When one app misreads what the
tags clearly hold and another app reads it right, that is recorded under `viewer_limits` in `pdf_answers.json`, and
the statement's list of viewer limits in `docs/ACCESSIBILITY_STATEMENT.md` must say so.

## Orientation and reflow

These need Node, and `npm ci` in `e2e/` with `npx playwright install chromium`. Make the samples first (step 1).

```bash
e2e/a11y/tools/pdf-in-docker.sh "$WORK" pdf_layout.py planted /work/planted
node e2e/a11y/pdf_layout/run.mjs "$WORK/planted" "$WORK/planted-seen"
node e2e/a11y/pdf_layout/run.mjs "$WORK/samples" "$WORK/seen"
e2e/a11y/tools/pdf-in-docker.sh "$WORK" pdf_layout.py check /work --date "$(date +%F)"
```

**Orientation (1.3.4).** A script looks in each file for anything that could hold it to one way round: a script, an
action of its own on opening, a form that lays itself out, or words such as "turn your phone sideways". PDF.js then
shows each file in a phone-sized window, upright, sideways and upright again. Every page and word must fit the width
each time. Planted: a file that asks the reader to turn the phone, a file with a script, and a viewer whose layout
stays as wide as a sideways screen. No real phone or tablet is turned, and other viewers are not tried.

**Reflow (1.4.10).** No PDF viewer's reflow view is tried. `pdf_layout/derive.js` instead makes a web
page from each file's tags alone, read with PDF.js, much as a reflow view does. The script measures it 320 CSS px
wide (WCAG's equal of 400% zoom). Words or pictures that are not on it count as lost, unless they are page numbers or
repeat words in the tags. Only a table with header cells may scroll sideways. Planted: words outside the tags, a
wide table without header cells, an image outside the tags, and a picture whose tag gives the wrong place. Then run three new judges as in step 3,
with the same words, on `bundle/batch1` to `batch3` (this `bundle` folder is made again by `check`; their
instructions are [`pdf_reflow_prompt.md`](pdf_reflow_prompt.md)), and:

```bash
e2e/a11y/tools/pdf-in-docker.sh "$WORK" pdf_layout.py score /work --judge "Claude Opus 5.6" --date "$(date +%F)"
```

This shows that the tags hold what a reflow view needs. It does not show how any one reflow viewer, such as Adobe
Acrobat's, draws them: none was tried.

**Text spacing (1.4.12)** is listed as not applying. W3C's guide to documents (WCAG2ICT) says the criterion "only
applies to non-web documents and software that are implemented using markup languages and allow the user to modify
these text spacing properties", and a PDF is neither. The reflow script also applies the web tests' wider spacing to
the narrow page, as an extra. That tries the page made from the tags, not the PDF.

## Keyboard

For 2.1.1, 2.1.2, 2.4.3, 2.4.7 and 2.4.11. It needs Docker only, with the samples of step 1 in `$WORK/samples`:

```bash
e2e/pdf-keys/all.sh "$WORK"
```

Chromium's PDF viewer and Firefox run on a virtual screen in a container with no network, and real key presses drive
them. Nothing is read from inside a viewer: what happened is learned from screenshots, and from which address the
viewer asked a server in the container for. The rules for a focus mark are the web pages' (`e2e/a11y/checks.js`).

- **Which link has the focus:** in a copy of the file, each link opens its own address, and the script presses Enter.
- **Order:** Tab, then Shift+Tab, against the order of the links in the tags.
- **Scrolling and links inside the file:** colored squares at the top and foot of each page, and where each link leads.
- **Leaving:** Tab must come back to the viewer's own buttons, and the address bar's key must work from a link.

`planted.py` makes copies of the code book with one fault each, and a viewer's answers for a criterion count only when
it failed them all (`pdf_keys_save.py`). The viewers run scripts differently, so each has its own planted keyboard
trap. Firefox never gives the focus to a link with no size, so for 2.4.7 it is proven by the link outside the page.

**Shift+Tab is proven wrong-able in Chromium only.** `planted-back` has the right order with Tab and a wrong one with
Shift+Tab, and Chromium reports the wrong order; `control-back`, the same file without the script, passes in both
viewers. Firefox could not be made to show a wrong order that the script could report: pressing Enter at the planted
field set its script off again, and the walk back then reached no link at all. That is a failure, but not the planted
one, so it does not count. Firefox's 2.4.3 answers rest on the planted wrong order with Tab (`planted-order`), on
`control-back`, and on this: a file passes the walk back only when Enter opened each link, in exact reverse order.
The answers are saved in `pdf_keyboard_answers.json`. To try some files only:
`e2e/pdf-keys/run.sh "$WORK" firefox samples out memo`, then read `$WORK/out/results.json` and the screenshots.

**The driver behind the answers of 2026-12-25**, by commit. A group kept from an earlier one did not run the code
that changed later.

| Files | Driver |
|---|---|
| The 4 samples with links, both viewers, and 35 without links in Chromium | 2a5157ce |
| The 37 samples without links in Firefox, and 2 in Chromium | 366bd757 |
| Planted: cropped, dead, order, off page, unsized, untabbed | 2a5157ce, with the files of 264da080 |
| Planted: keyboard trap (Chromium), held field (Firefox), Shift+Tab (Chromium), control (both) | 977e0688 |

**Preview and Safari** are tried in the virtual machine, with VoiceOver off:

```bash
VOICEOVER_VM=voiceover2 e2e/pdf-keys/mac-all.sh "$WORK"
```

On 2026-12-25 (macOS 26.6.2) neither moved the keyboard to any link: not in DocketHall's files, and not in a small
file made by hand (`control.py`), so it is the viewer's doing. The settings on were "Keyboard navigation" and Safari's
"Press Tab to highlight each item on a webpage", with Tab and with Option+Tab. Control+Tab, tried once by hand-written
script on the small file, moved among Preview's toolbar buttons and Safari's tabs, not to a link. Full Keyboard Access was
**not tried**: in the virtual machine it is greyed out in the Accessibility Shortcuts panel, the keyboard skips its
switch in System Settings, and writing its setting or clicking by script left it off. Scrolling keys worked.

**Tried by a person, not by these scripts** (2026-12-25, a real Mac with Full Keyboard Access on, one 3-page agenda
packet from an earlier DocketHall version): in Google Chrome, Tab reached a link in the contents and Space went to its
page. In Preview, Tab highlighted each page as a whole, then started over, and reached no link in well over 20 presses.
In Safari, Tab only went round Safari's top bar and never into the document. This is one file, and it counts toward no
criterion. The advice to residents: on a Mac, to follow links in a PDF by keyboard, try Google Chrome or Firefox
(Firefox was tried only by the scripts, in Linux).

| What happens | What to do |
|---|---|
| "Chromium did not show" a file | The Mac is busy. Run again with less else going on |
| Shift+Tab is off by one link in one viewer | A lost key press. The script waits to see each Tab land, and opens the file anew when a walk did not arrive where the first one did; check that this still works |
| A run takes far longer than usual | Check that the container has no network: Firefox otherwise downloads at each start |

## The Matterhorn Protocol

`e2e/a11y/tools/wcag-run.sh pdf --only pdf-85-matterhorn` tests the same samples, and two more, against each failure condition of the
[Matterhorn Protocol 1.1](https://pdfa.org/resource/the-matterhorn-protocol/), the list of ways a PDF can fail PDF/UA-1.
[`matterhorn/RESULTS.md`](matterhorn/RESULTS.md) has the results. It is not a certification, and no person judged.

| File | What it holds |
|---|---|
| `matterhorn/conditions.json` | The 137 conditions, and under `test` how each is tested: veraPDF rules (`verapdf`), a fault a script looks for (`checks`), a thing a script finds absent (`absent`), or the AI judge (`judge`) |
| `e2e/a11y/tools/matterhorn_checks.py` | The scripts, each with small PDFs that hold its fault. No report is written if one is missed |
| `e2e/a11y/tools/matterhorn_exam.py`, `matterhorn/judge_prompt.md` | The faulty and sound files hidden among the judge's samples, and its instructions |
| `matterhorn/answers.json` | The judge's answers, kept until the sample changes. Never edit it |
| `e2e/a11y/tools/matterhorn.py`, `e2e/a11y/tools/matterhorn_file.py`, `e2e/a11y/tools/matterhorn_materials.py` | The run, the reading of a PDF, and what the judge is shown |

veraPDF is itself tested on the PDF/UA-1 files of its own corpus, at a fixed commit, which the step downloads (30 MB). When a PDF
gets something new, such as a form field, "Does not apply" turns into "Not tested". Then give that condition a test in
`conditions.json`; do not remove the script that found it.

## Zoom in a viewer

This asks whether every word of a page can be reached at 200% and 400% zoom, whole and sharp, in Chromium's PDF
viewer and in Firefox:

```bash
e2e/pdf-keys/zoom.sh "$WORK" chromium samples zoom utility_statement:1 report_doli:1
e2e/pdf-keys/zoom.sh "$WORK" firefox samples zoom utility_statement:1 report_doli:1
```

It scrolls over each page with the mouse wheel, lays each screenshot on the page as another program drew it, and
fails a word that no screenshot shows whole, or that is blurred or covered. Four planted faults, made from the first
page named, must fail: a page cut off, words covered, a blurred page, and a reader who cannot scroll sideways.
Look at `$WORK/zoom/<viewer>/`: `results.json`, each view, and `words-seen.png` with a green box around each word that
passed. The check runs by hand; it is not a step of the full test.

## 6. Publish the results and update the statement

To see the results without saving them, run the command below without `--publish`; it writes
`$WORK/report/PDF_WCAG_RESULTS.md`. To publish, commit the code first, so that the results can name its commit. Then:

```bash
e2e/a11y/tools/pdf-in-docker.sh "$WORK" generate_a11y_evidence.py --pdf-samples /work/samples --out /work/report --publish
```

This writes `api/app/modules/communications/pages/pdf_accessibility_results.json`, which each city's accessibility
statement shows, and the tables in `docs/ACCESSIBILITY_STATEMENT.md`. A kind passes a criterion only when each of its
samples has a kept, passing answer for every way the criterion needs. Read the report before you commit it. The words
around the tables, in the statement and in `accessibility_results.py`, are public wording: have a fresh AI agent check
that they claim no more than the tests showed, above all that no person checked. Then run
`tests/rules/test_pdf_accessibility_report.py` in CI by pushing.

## When to repeat

- Before a release.
- After a change to how any PDF is drawn (`api/app/pdf/`, `agenda_pdf/`, or a builder), or to a kind of PDF. A sample
  that reads differently loses its answers, and its kind shows "Not tested" until it is judged and recorded again.
- When veraPDF, macOS, Safari, Chrome or the judge's model changes.

A change that only moves things on the page can keep the same words and tags. Judge and record again after a change
to layout or color, even though the fingerprint may not change.

## What a person may still check

The tests do not cover these, and the statement must not claim them:

- Orientation (1.3.4) on a real phone or tablet, and reflow (1.4.10) in a real viewer's reflow view.
- The keyboard in Adobe Acrobat, Edge or a phone viewer, and Firefox on a Mac.
- A person who uses a screen reader, listening. Nobody has.
- Windows screen readers, Adobe Acrobat, Firefox, and Google Chrome itself (Chrome for Testing was used).
- Printing and mailing: whether text is large enough on paper, and addresses fit an envelope window.
- A city's own logo, files and words.
