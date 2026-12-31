"""A result for each failure condition of the Matterhorn Protocol 1.1 and each kind of PDF that DocketHall makes.

    e2e/a11y/tools/pdf-in-docker.sh <work> matterhorn.py <command> /work ...

- files:  copies the samples to <work>/matterhorn/samples, adds two that only this test needs, and writes planted/
- bundle: folders for AI judges, with the samples that changed and hidden faults (e2e/a11y/tools/matterhorn_exam.py)
- score:  keeps a judge's answers for a condition only when it caught every fault planted for that condition
- refused: lists what a judge said no to
- report: puts veraPDF's results, the script checks and the judge's answers together

e2e/a11y/matterhorn/conditions.json lists the conditions and how each is tested. e2e/a11y/tools/wcag-step-pdf-85-matterhorn.sh
runs all of it, veraPDF too.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterable
import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import tempfile
from typing import Any

import pdf_a11y_results as wcag
import pdf_changed
import pdf_judge

ROOT = pathlib.Path(__file__).resolve().parents[3]
HOME = ROOT / "e2e/a11y/matterhorn"
CONDITIONS, PROMPT, ANSWERS = HOME / "conditions.json", HOME / "judge_prompt.md", HOME / "answers.json"
RESULTS, DOCUMENT = HOME / "results.json", HOME / "RESULTS.md"
WAY = "judge"
FAILED, UNTESTED, PASSED, ABSENT, NO_TEST = "Did not pass", "Not tested", "Passed", "Does not apply", "No test"
WORST = (FAILED, UNTESTED, PASSED, ABSENT, NO_TEST)
PER_JUDGE = 11  # samples. Each judge gets the whole exam too


def conditions() -> dict[str, dict[str, Any]]:
    return json.loads(CONDITIONS.read_text(encoding="utf-8"))["criteria"]


def judged_conditions() -> tuple[str, ...]:
    return tuple(number for number, one in conditions().items() if one["test"].get("judge"))


def load_answers() -> dict[str, Any]:
    return json.loads(ANSWERS.read_text(encoding="utf-8")) if ANSWERS.exists() else {"answers": {}, "rounds": {}}


# ----- the files -----


def write_files(work: pathlib.Path) -> None:
    samples, planted = work / "matterhorn/samples", work / "matterhorn/planted"
    for folder in (samples, planted):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
    for path in sorted((work / "samples").glob("*.pdf")):
        shutil.copy(path, samples)
    for name, data in more_samples().items():
        (samples / name).write_bytes(data)
    (planted / "missing-glyph.pdf").write_bytes(missing_glyph())
    print(f"{len(list(samples.glob('*.pdf')))} samples in {samples}")


def more_samples() -> dict[str, bytes]:
    """A Word file with footnotes and endnotes, and draft minutes long enough for several pages."""
    wcag.script_checks()  # puts the API's folder on the path
    from app.modules.agendas.agenda_pdf import build_minutes_pdf, render_single_document_pdf
    import pdf_ua_fixtures as fixtures

    agenda, files = fixtures.sample_agenda()
    item = agenda["items"][0]
    word = {"id": 1, "position": 1, "title": "Report on the lake", "filename": "report.docx", "doc_type": "DOCX", "alt_text": ""}
    many = [{**item, "id": number, "position": number, "title": f"{item['title']}, part {number}"} for number in range(1, 30)]
    return {
        "attachment_docx_notes.pdf": render_single_document_pdf(item, word, fixtures.docx_notes_bytes()),
        "agenda_minutes_draft_long.pdf": build_minutes_pdf(
            {**agenda, "items": many, "minutes_status": "draft"}, files.__getitem__, preferences={}, watermark_draft=True),
    }


def missing_glyph() -> bytes:
    """Text with a character that the embedded font does not hold. veraPDF's own test files have none."""
    from matterhorn_checks import change
    import pdf_judge_exam as exam
    from pypdf.generic import DecodedStreamObject, NameObject

    def on(writer: Any) -> None:
        page = writer.pages[0]
        drawing, times = re.subn(rb"<[0-9a-fA-F]{4}", b"<fff0", page.get_contents().get_data(), count=1)
        if not times:
            raise ValueError("The page has no text to change")
        stream = DecodedStreamObject()
        stream.set_data(drawing)
        page[NameObject("/Contents")] = writer._add_object(stream)

    return change(exam._doc("Fees", "<h1>Fees</h1><p>Words</p>"), on)


# ----- the judge -----


def fingerprints(folder: pathlib.Path) -> dict[str, str]:
    import matterhorn_materials as materials

    marks = {path.name: materials.fingerprint(path) for path in sorted(folder.glob("*.pdf"))}
    if not marks:
        raise SystemExit(f"No PDFs in {folder}")
    return marks


def lacking(marks: dict[str, str], answers: dict[str, Any], again: Iterable[str] = (), fresh: bool = False) -> list[str]:
    return [
        name for name, mark in marks.items()
        if fresh or name in again or any(c not in answers.get(mark, {}).get(WAY, {}) for c in judged_conditions())
    ]


def bundle(samples: pathlib.Path, out: pathlib.Path, names: list[str]) -> None:
    """Folders that hold nothing but the materials. The key stays outside them."""
    import matterhorn_exam as exam
    import matterhorn_materials as materials

    prompt = PROMPT.read_text(encoding="utf-8").split("\n---\n", 1)[1].lstrip()
    count = (len(names) + PER_JUDGE - 1) // PER_JUDGE
    key: dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as made:
        exam.write(pathlib.Path(made))
        planted = [(pathlib.Path(made) / f"{name}.pdf", (condition, good)) for name, condition, good, _ in exam.files()]
        for number in range(1, count + 1):
            folder = out / f"batch{number}"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "instructions.md").write_text(prompt, encoding="utf-8")
            batch = [*((samples / name, None) for name in names[number - 1::count]), *planted]
            batch.sort(key=lambda item: hashlib.sha256(f"{number} {item[0].name}".encode()).digest())
            for position, (path, truth) in enumerate(batch, 1):
                name = f"doc{position:02d}"
                (folder / f"{name}.txt").write_text(materials.describe(path), encoding="utf-8")
                materials.draw(path, folder, name)
                key[f"batch{number}/{name}"] = (
                    {"planted": truth[0], "good": truth[1], "file": path.stem} if truth
                    else {"sample": path.name, "fingerprint": materials.fingerprint(path)}
                )
    (out / "key.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {count} batch folders for {len(names)} samples, and key.json, to {out}")


def score(out: pathlib.Path, marks: dict[str, str], judge: str, day: str) -> int:
    """0 when every sample has every answer. 3 when a judge missed a planted fault, so that some answers do not count."""
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    said = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in out.glob("batch*/answers.json")}
    waiting = sorted({name.split("/")[0] for name in key} - set(said))
    if waiting:
        raise SystemExit(f"No answers yet from: {', '.join(waiting)}")
    found = pdf_judge.score(key, said, WAY, judged_conditions())
    for row in found["exam"]:
        if row["missed"] or row["good_refused"]:
            print(f"{row['batch']} {row['criterion']}: missed {row['missed']}, refused good {row['good_refused']}, counts: {row['counts']}")
    judged = {entry["fingerprint"] for entry in key.values() if "sample" in entry}
    saved = pdf_changed.merge(load_answers(), found, WAY, judge, day, set(marks.values()), judged)
    ANSWERS.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    left = lacking(marks, saved["answers"])
    if left:
        print(f"Still without every answer, because a judge missed a planted fault or a sample was not judged: {', '.join(left)}")
    return 3 if left else 0


def refused(marks: dict[str, str], answers: dict[str, Any]) -> list[str]:
    return [
        f"{name} {condition}: {said['why']}" for name, mark in marks.items()
        for condition, said in sorted(answers.get(mark, {}).get(WAY, {}).items()) if not said["pass"]
    ]


# ----- veraPDF -----


def rules_run(report: pathlib.Path) -> dict[str, dict[str, tuple[int, int]]]:
    """For each file in a veraPDF report made with --success: each rule, with how many checks passed and failed."""
    found = {}
    for job in json.loads(report.read_text(encoding="utf-8"))["report"]["jobs"]:
        rows = [row for result in job.get("validationResult", []) for row in result["details"]["ruleSummaries"]]
        found[pathlib.PurePath(job["itemDetails"]["name"]).name] = {
            f"{row['clause']}-{row['testNumber']}": (row.get("passedChecks", 0), row["failedChecks"]) for row in rows
        }
    return found


def proven(planted: dict[str, dict[str, tuple[int, int]]]) -> dict[str, set[str]]:
    """For each rule, the faulty files it caught. Raises when a rule in conditions.json caught none."""
    caught: dict[str, set[str]] = {}
    for name, rules in planted.items():
        for rule, (_, failed) in rules.items():
            if failed:
                caught.setdefault(rule, set()).add(name)
    wanted = {rule for one in conditions().values() for rule in one["test"].get("verapdf", [])}
    if wanted - set(caught):
        raise SystemExit(f"veraPDF caught no planted fault with these rules: {', '.join(sorted(wanted - set(caught)))}")
    return caught


# ----- the results -----


def result(test: dict[str, Any], rules: dict[str, tuple[int, int]], scripts: dict[str, Any], said: dict[str, bool]) -> str:
    """One condition for one sample.

    `rules` is what veraPDF did, by rule; `scripts` what each script found; `said` the judge's answer under "judge", or nothing.
    A thing that should be absent and is there is not a fault by itself: it means that the condition needs a test.
    """
    if test.get("no_test"):
        return NO_TEST
    parts = []
    for rule in test.get("verapdf", []):
        passed, failed = rules.get(rule, (0, 0))
        parts.append(FAILED if failed else PASSED if passed else ABSENT)
    parts += [ABSENT if scripts[name] is None else FAILED if scripts[name] else PASSED for name in test.get("checks", [])]
    if "judge" in test:
        parts.append({True: PASSED, False: FAILED, None: UNTESTED}[said.get("judge")])
    if FAILED in parts:
        return FAILED
    if "absent" in test:
        return UNTESTED if scripts[test["absent"]] else ABSENT
    if "only_with" in test and not scripts[test["only_with"]]:
        return ABSENT
    return next(name for name in WORST if name in parts)


def problems(test: dict[str, Any], rules: dict[str, tuple[int, int]], scripts: dict[str, Any], why: str) -> list[str]:
    found = [f"veraPDF rule {rule} failed" for rule in test.get("verapdf", []) if rules.get(rule, (0, 0))[1]]
    for name in [*test.get("checks", []), *([test["absent"]] if "absent" in test else [])]:
        found += scripts[name] or []
    return [*found[:3], *([why] if why else [])]


def each_sample(samples: pathlib.Path) -> dict[str, dict[str, Any]]:
    """What every script found in every sample."""
    import matterhorn_checks as checks
    from matterhorn_file import File

    found = {}
    for path in sorted(samples.glob("*.pdf")):
        file = File(path.read_bytes())
        found[path.name] = {name: check(file) for name, check in {**checks.ABSENT, **checks.CHECKS, **checks.ONLY_WITH}.items()}
    return found


def put_together(
    asked: dict[str, dict[str, Any]], kinds: list[dict[str, Any]], scripts: dict[str, dict[str, Any]], rules: dict[str, Any],
    marks: dict[str, str], answers: dict[str, Any],
) -> list[dict[str, Any]]:
    rows = []
    for number, one in asked.items():
        test = asked[one["test"]["same_as"]]["test"] if "same_as" in one["test"] else one["test"]
        asks = one["test"].get("same_as", number)
        by_kind: dict[str, set[str]] = {}
        notes: list[str] = []
        for name, seen in scripts.items():
            said = answers.get(marks[name], {}).get(WAY, {}).get(asks)
            # A sample that veraPDF did not read is not tested by it
            got = UNTESTED if "verapdf" in test and name not in rules else result(test, rules.get(name, {}), seen, {"judge": said["pass"]} if said else {})
            by_kind.setdefault(wcag.kind_of(name, kinds), set()).add(got)
            if got in (FAILED, UNTESTED):
                notes += [f"{name}: {what}" for what in problems(test, rules.get(name, {}), seen, (said or {}).get("why", ""))]
        results = {k["id"]: next((w for w in WORST if w in by_kind.get(k["id"], {UNTESTED})), UNTESTED) for k in kinds}
        rows.append({"id": number, "title": one["title"], "results": results, "note": " ".join(notes)})
    return rows


def overall(row: dict[str, Any]) -> str:
    return next(name for name in WORST if name in row["results"].values())


def how(test: dict[str, Any], results: set[str]) -> str:
    ways = []
    if test.get("no_test"):
        return "The protocol gives no test"
    if "same_as" in test:
        return f"As {test['same_as']}"
    if test.get("verapdf"):
        ways.append(f"veraPDF {', '.join(test['verapdf'])}")
    if test.get("checks"):
        ways.append(f"script ({', '.join(name.replace('_', ' ') for name in test['checks'])})")
    if test.get("absent"):
        ways.append(f"script (absent: {test['absent'].replace('_', ' ')})")
    if test.get("only_with"):
        ways.append(f"script ({test['only_with'].replace('_', ' ')})")
    if test.get("judge") and results != {ABSENT}:
        ways.append("AI judge")
    return "; ".join(ways)


def planted_for(number: str, test: dict[str, Any], caught: dict[str, set[str]], given: dict[str, int], exams: list[dict[str, Any]]) -> str:
    """How many faults were planted for this condition, and how many were found."""
    if "same_as" in test:
        number, test = test["same_as"], conditions()[test["same_as"]]["test"]
    files = len(set().union(*(caught[rule] for rule in test.get("verapdf", []))))
    made = sum(given[name] for name in [*test.get("checks", []), *(test[name] for name in ("absent", "only_with") if name in test)])
    mine = [row for row in exams if row["criterion"] == number]
    asked, missed = sum(row["faulty"] for row in mine), sum(len(row["missed"]) for row in mine)
    told = [f"{files} by veraPDF"] if files else []
    return "; ".join([*told, f"{made + asked - missed} of {made + asked}"] if made + asked else told)


def document(saved: dict[str, Any], planted: dict[str, str], samples: int, corpus: int, exams: list[dict[str, Any]]) -> str:
    asked, rows, names = conditions(), saved["criteria"], {k["id"]: k["name"] for k in saved["kinds"]}
    source = json.loads(CONDITIONS.read_text(encoding="utf-8"))
    counts = Counter(overall(row) for row in rows)
    every = Counter(value for row in rows for value in row["results"].values())
    lacks = sorted({row["criterion"] for row in exams if not row["counts"]})
    judge = f"{saved['judge']} answered the conditions marked \"AI judge\"." if saved["judge"] else "not used."

    def note(row: dict[str, Any]) -> str:
        values = row["results"]
        if len(set(values.values())) == 1:
            return row["note"]
        most = Counter(values.values()).most_common(1)[0][0]
        rest = [f"{name}: {', '.join(names[k] for k, v in values.items() if v == name)}." for name in WORST if name != most and name in values.values()]
        return " ".join([f"{most} for all but these.", *rest, row["note"]]).strip()

    lines = [
        "# Matterhorn Protocol 1.1: test results for the PDFs that DocketHall makes",
        "",
        "Written by `e2e/a11y/tools/matterhorn.py`. Do not edit it by hand.",
        "",
        f"**Commit:** `{saved['version']}`  ",
        f"**Put together:** `{saved['tested_at']}`  ",
        f"**Conditions:** {len(rows)}. " + ", ".join(f"{name}: {counts[name]}" for name in WORST) + ".  ",
        f"**Each condition for each kind of PDF:** {len(rows) * len(names)} results. " + ", ".join(f"{name}: {every[name]}" for name in WORST) + ".  ",
        f"**AI judge:** {judge} No person judged anything here, and no person has checked its answers.",
        "",
        f"These are DocketHall's own tests, on {samples} made-up samples of {len(names)} kinds of PDF. They are not an independent audit, and "
        "**not a certification of PDF/UA**. They do not cover files that a city or anyone else uploads.",
        "",
        "The protocol calls 48 conditions work for a person (H). Here a script decides those that the file itself settles, and an AI "
        "model the rest. That is less than the protocol asks for.",
        "",
        "## What the results mean",
        "",
        "- **Passed**: every sample of that kind passed every test listed. For a condition that an AI judge answered, a file with nothing of "
        "the kind, such as no formula, also passes.",
        "- **Does not apply**: a script found that no sample holds what the condition is about, or veraPDF found nothing to check. If a later "
        'version adds such a thing, the result turns into "Not tested" and `e2e/a11y/tools/wcag-run.sh --check` fails.',
        "- **No test**: the protocol itself gives no test.",
        "- One row can differ by kind. `results.json` has every result.",
        "",
        "## How the tests were tested",
        "",
        f"- **veraPDF** caught at least one planted fault with every rule named below. The faults are {corpus} files: the PDF/UA-1 part of the "
        "[veraPDF corpus](https://github.com/veraPDF/veraPDF-corpus), and one of our own for rule 7.21.4.1-2, which the corpus does not cover. "
        'The table says how many files its rules caught ("3 by veraPDF").',
        "- **Each script check** found every fault planted for it, or no report is written, and does not object to a sound file.",
        "- **An AI judge's** answers for a condition count only when that judge caught every fault planted for it. Each judge got the faulty "
        "and sound files mixed with the samples, and was not told so of any one file."
        + (f" In at least one round a judge missed a fault for {', '.join(lacks)}; those answers were thrown away and a new judge asked." if lacks else ""),
        "",
        "## The count",
        "",
        source["counts"]["note"],
        "",
        "## What these tests do not show",
        "",
        "- WeasyPrint ends a paragraph, list or table at the foot of a page and starts a new one on the next, and tags a repeated table header "
        "again. A screen reader meets one long table as several.",
        "- A Word file's headings below level 6 become level 6. No sample has one, and 14-005 would turn into \"Not tested\" if one did.",
        "- 31-010 rests on the license file of the Liberation fonts (SIL Open Font License 1.1) and on the fonts' own flags. No lawyer read it.",
        "",
        "## The results",
        "",
    ]
    heading = ""
    for row in rows:
        one = asked[row["id"]]
        if one["checkpoint"] != heading:
            heading = one["checkpoint"]
            lines += ["", f"### {row['id'][:2]} {heading}", "", "| Condition | Type | Result | Tested | Planted faults caught | Notes |", "|---|---|---|---|---|---|"]
        cells = [
            f"{row['id']} {one['title']}", "–" if one["how"] == "--" else one["how"], overall(row), how(one["test"], set(row["results"].values())),
            planted[row["id"]], note(row),
        ]
        lines.append("| " + " | ".join(cell.replace("|", "\\|").replace("<", "&lt;") for cell in cells) + " |")
    credit = source["source"]
    lines += [
        "", "## Kinds of PDF tested", "", *(f"- {name}" for name in names.values()), "",
        "## Source", "",
        f"The conditions are from the [{credit['title']}]({credit['url']}), {credit['copyright']}, under the "
        f"[{credit['license']} license]({credit['license_url']}). Line breaks were removed and two typing errors in 01-006 were mended. "
        "The PDF Association has not seen or approved this test.",
        "", "How to repeat the tests: `e2e/a11y/RUNNING.md`.",
    ]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)) + "\n"


def report(work: pathlib.Path) -> int:
    import matterhorn_checks as checks

    here = work / "matterhorn"
    given = checks.prove()
    planted = rules_run(here / "planted.json")
    caught = proven(planted)
    rules = rules_run(here / "verapdf.json")
    marks, kept, asked = fingerprints(here / "samples"), load_answers(), conditions()
    kinds = wcag.load_criteria()[0]
    round_ = kept["rounds"].get(WAY, {})
    rows = put_together(asked, kinds, each_sample(here / "samples"), rules, marks, kept["answers"])
    now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    saved = {
        "tested_at": now, "version": os.environ.get("A11Y_COMMIT", ""), "judge": round_.get("judge", ""),
        "kinds": [{"id": k["id"], "name": k["name"]} for k in kinds], "criteria": rows,
    }
    exams = round_.get("exam", [])
    RESULTS.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    faults = {number: planted_for(number, one["test"], caught, given, exams) for number, one in asked.items()}
    failing = sum(any(failed for _, failed in one.values()) for one in planted.values())
    DOCUMENT.write_text(document(saved, faults, len(marks), failing, exams), encoding="utf-8")
    print(f"Wrote {RESULTS} and {DOCUMENT}: {dict(Counter(overall(row) for row in rows))}")
    for row in rows:
        if overall(row) in (FAILED, UNTESTED):
            print(f"  {row['id']} {row['title'][:80]}: {overall(row)}. {row['note'][:300]}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("files", "bundle", "score", "refused", "report"))
    parser.add_argument("work", type=pathlib.Path)
    parser.add_argument("--out", type=pathlib.Path, help="the folder for judges")
    parser.add_argument("--again", default="", help="names of samples to judge again, with spaces between")
    parser.add_argument("--fresh", action="store_true", help="judge every sample")
    parser.add_argument("--judge", default="")
    parser.add_argument("--date", default="")
    args = parser.parse_args()
    if args.command == "files":
        write_files(args.work)
        return 0
    if args.command == "report":
        return report(args.work)
    marks = fingerprints(args.work / "matterhorn/samples")
    if args.command == "score":
        return score(args.out, marks, args.judge, args.date)
    if args.command == "refused":
        wrong = refused(marks, load_answers()["answers"])
        if wrong:
            print("A judge said no. Fix the PDF, commit and run this again, or use --again with the sample if the judge is wrong:")
            print("\n".join(f"  {line}" for line in wrong))
        return 1 if wrong else 0
    names = lacking(marks, load_answers()["answers"], args.again.split(), args.fresh)
    if names:
        bundle(args.work / "matterhorn/samples", args.out, names)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
