"""Judge and record only the PDF samples that changed. The rest keep the answers they have.

A sample needs a judge when its fingerprint has no kept answer for every criterion of that way of testing. This picks
those samples for e2e/a11y/tools/pdf_judge.py and e2e/voiceover/pdf/record.sh, and adds the new answers to the old ones.
Run it through e2e/a11y/tools/pdf-in-docker.sh. e2e/a11y/tools/wcag-run.sh does all of it.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import tempfile
from typing import Any

import pdf_a11y_results as results
import pdf_judge

WAYS = {"judge": pdf_judge.CRITERIA, "voiceover": ("1.3.1", "1.3.2", "4.1.2"), "reflow_judge": ("1.4.10",)}


def load_answers() -> dict[str, Any]:
    return json.loads(pdf_judge.ANSWERS.read_text(encoding="utf-8")) if pdf_judge.ANSWERS.exists() else {"answers": {}, "rounds": {}}


def lacking(marks: dict[str, str], answers: dict[str, Any], way: str, again: tuple[str, ...] = (), fresh: bool = False) -> list[str]:
    """The samples (name: fingerprint) that need this way of testing. `again` names some that do whatever was answered."""
    return [
        name for name, mark in sorted(marks.items())
        if fresh or name in again or any(c not in answers.get(mark, {}).get(way, {}) for c in WAYS[way])
    ]


def merge(saved: dict[str, Any], found: dict[str, Any], way: str, judge: str, day: str, current: set[str], judged: set[str]) -> dict[str, Any]:
    """Adds a round's answers. `current` holds the fingerprints of today's samples: other answers are of no more use.

    `judged` holds the fingerprints this round was asked about. Their old answers go, even where the new ones do not count.
    """
    mine = (way, "viewer_limits") if way == "voiceover" else (way,)
    answers = {}
    for mark, row in saved["answers"].items():
        if mark in current:
            answers[mark] = {k: v for k, v in row.items() if not (mark in judged and k in mine)}
    for mark, row in found["answers"].items():
        if mark in judged:
            answers.setdefault(mark, {"sample": row["sample"]}).update(row)
    before = saved["rounds"].get(way, {})
    keep_exams = any(way in row and mark not in judged for mark, row in answers.items())
    exams = [*(before.get("exam", []) if keep_exams else []), *({**row, "batch": f"{day} {row['batch']}"} for row in found["exam"])]
    judges = " and ".join(dict.fromkeys([*(before["judge"].split(" and ") if keep_exams else []), *judge.split(" and ")]))
    return {
        "answers": {mark: row for mark, row in sorted(answers.items(), key=lambda item: item[1]["sample"]) if len(row) > 1},
        "rounds": {**saved["rounds"], way: {**before, "judge": judges, "date": day, "exam": exams}},
    }


def heard_with(before: str, macos: str, samples: int, in_all: int) -> str:
    """The screen reader and the apps, in words. Versions of macOS used for older recordings that still count stay."""
    old = before.removeprefix("VoiceOver on macOS ").split(" (")[0].split(" and ") if before else []
    versions = " and ".join(dict.fromkeys([*old, macos]))
    return f"VoiceOver on macOS {versions} (all {samples} samples in Preview, and {in_all} of them in Safari and Chrome for Testing too)"


def refused(marks: dict[str, str], answers: dict[str, Any], way: str, explained: set[str]) -> list[str]:
    """What a judge said no to in today's samples, but for criteria whose failure pdf_criteria.json already explains."""
    return [
        f"{name} {criterion}: {verdict['why']}" for name, mark in sorted(marks.items())
        for criterion, verdict in sorted(answers.get(mark, {}).get(way, {}).items()) if not verdict["pass"] and criterion not in explained
    ]


def fingerprints(folder: pathlib.Path) -> dict[str, str]:
    import pdf_judge_materials as materials

    marks = {path.name: materials.fingerprint(path) for path in sorted(folder.glob("*.pdf"))}
    if not marks:
        raise SystemExit(f"No PDFs in {folder}")
    return marks


def to_record(samples: pathlib.Path, recording: pathlib.Path, out: pathlib.Path, names: list[str], marks: dict[str, str]) -> None:
    """Fills `out` with the samples to record. What an earlier try recorded of the same sample is kept."""
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    (recording / "samples").mkdir(parents=True, exist_ok=True)
    kept = fingerprints(recording / "samples") if any((recording / "samples").glob("*.pdf")) else {}
    for name, mark in kept.items():
        if name not in names or marks[name] != mark:
            for note in [recording / "samples" / name, *recording.rglob(f"{pathlib.Path(name).stem}.txt")]:
                note.unlink()
    for name in names:
        # Two sets of samples differ in made-up numbers, and record.sh wants the very file it recorded.
        source = recording / "samples" / name
        shutil.copy(source if source.exists() else samples / name, out / name)


def bundle_heard(samples: pathlib.Path, recording: pathlib.Path, out: pathlib.Path, names: list[str], marks: dict[str, str]) -> None:
    """Like pdf_judge.py bundle-heard, with only the samples in `names`, and a judge only where there is one of them."""
    import pdf_judge_heard as heard

    recorded = fingerprints(recording / "samples") if any((recording / "samples").glob("*.pdf")) else {}
    missing = [name for name in names if recorded.get(name) != marks[name]]
    if missing:
        raise SystemExit(f"Record these with VoiceOver first: {', '.join(missing)}")
    wanted = {pathlib.Path(name).stem for name in names}
    with tempfile.TemporaryDirectory() as made:
        words, files = pathlib.Path(made) / "words", pathlib.Path(made) / "files"
        words.mkdir()
        files.mkdir()
        # The planted faults are made from other samples' words, so those come along.
        for stem in sorted(wanted | {source for _, _, source, _ in heard.PLANTED}):
            shutil.copy(heard.WORDS / f"{stem}.txt", words)
            shutil.copy((recording / "samples" if stem in wanted else samples) / f"{stem}.pdf", files)
        heard.WORDS = words
        heard.bundle(files, out, seed=1)
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    for doc in [doc for doc, entry in key.items() if "sample" in entry and entry["sample"] not in names]:
        del key[doc]  # here only because a planted fault is made from it
        batch, name = doc.split("/")
        for path in [*(out / batch).glob(f"{name}.*"), *(out / batch).glob(f"{name}-*")]:
            path.unlink()
    used = {doc.split("/")[0] for doc, entry in key.items() if "sample" in entry}
    for folder in out.glob("batch*"):
        if folder.name not in used:
            shutil.rmtree(folder)
    key = {doc: entry for doc, entry in key.items() if doc.split("/")[0] in used}
    (out / "key.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")
    print(f"Kept {len(used)} of them: only those with a sample to judge")


def bundle_reflow(work: pathlib.Path, out: pathlib.Path, names: list[str]) -> None:
    """Like the folders pdf_layout.py check makes, with only the samples in `names`. `work` holds what it and run.mjs wrote."""
    import pdf_layout

    with tempfile.TemporaryDirectory() as made:
        for name in names:
            shutil.copy(work / "samples" / name, made)
        batches = (len(names) + 13) // 14
        pdf_layout.bundle(pathlib.Path(made), work / "seen", work / "planted", work / "planted-seen", out, batches)
    print(f"Wrote {batches} batch folders and key.json to {out}")


def score(bundle: pathlib.Path, samples: pathlib.Path, way: str, judge: str, day: str, macos: str) -> int:
    key = json.loads((bundle / "key.json").read_text(encoding="utf-8"))
    said = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in bundle.glob("batch*/answers.json")}
    waiting = sorted({name.split("/")[0] for name in key} - set(said))
    if waiting:
        raise SystemExit(f"No answers yet from: {', '.join(waiting)}")
    found = pdf_judge.score(key, said, way, WAYS[way])
    for row in found["exam"]:
        if row["missed"] or row["good_refused"]:
            print(f"{row['batch']} {row['criterion']}: missed {row['missed']}, refused good {row['good_refused']}, counts: {row['counts']}")
    marks = fingerprints(samples)
    judged = {entry["fingerprint"] for entry in key.values() if "sample" in entry}
    saved = merge(load_answers(), found, way, judge, day, set(marks.values()), judged)
    if way == "voiceover":
        words = [path.read_text(encoding="utf-8") for path in (results.ROOT / "e2e/voiceover/pdf/heard").glob("*.txt")]
        before = saved["rounds"][way].get("heard", "") if any(way in row and mark not in judged for mark, row in saved["answers"].items()) else ""
        saved["rounds"][way]["heard"] = heard_with(before, macos, len(marks), sum("##### Safari" in text for text in words))
    pdf_judge.ANSWERS.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    failed = [(row["sample"], c, v["why"]) for row in found["answers"].values() for c, v in row[way].items() if not v["pass"]]
    print(f"{len(judged)} samples judged, {len(failed)} failures")
    for sample, criterion, why in sorted(failed):
        print(f"  {sample} {criterion}: {why}")
    left = lacking(marks, saved["answers"], way)
    if left:
        print(f"Still without every answer, because a judge missed a planted fault or a sample was not judged: {', '.join(left)}")
    return 3 if left else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("needed", "refused", "pick", "to-record", "bundle-heard", "bundle-reflow", "score"))
    parser.add_argument("samples", type=pathlib.Path)
    parser.add_argument("--way", choices=tuple(WAYS), required=True)
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--recording", type=pathlib.Path)
    parser.add_argument("--again", default="", help="names of samples to do again, with spaces between")
    parser.add_argument("--fresh", action="store_true", help="every sample")
    parser.add_argument("--judge", default="")
    parser.add_argument("--date", default="")
    parser.add_argument("--macos", default="")
    args = parser.parse_args()
    if args.command == "score":
        return score(args.out, args.samples, args.way, args.judge, args.date, args.macos)
    marks = fingerprints(args.samples)
    if args.command == "refused":
        explained = {c["id"] for c in results.load_criteria()[1] if c.get("failure")}
        wrong = refused(marks, load_answers()["answers"], args.way, explained)
        if wrong:
            print("A judge said no. Fix the PDF, commit and run this again, or use --again with the sample if the judge is wrong:")
            print("\n".join(f"  {line}" for line in wrong))
        return 1 if wrong else 0
    names = lacking(marks, load_answers()["answers"], args.way, tuple(args.again.split()), args.fresh)
    print("\n".join(names))
    if not names or args.command == "needed":
        return 0
    if args.command == "pick":
        shutil.rmtree(args.out, ignore_errors=True)
        args.out.mkdir(parents=True)
        for name in names:
            shutil.copy(args.samples / name, args.out)
    elif args.command == "to-record":
        to_record(args.samples, args.recording, args.out, names, marks)
    elif args.command == "bundle-reflow":
        bundle_reflow(args.samples.parent, args.out, names)
    else:
        bundle_heard(args.samples, args.recording, args.out, names, marks)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
