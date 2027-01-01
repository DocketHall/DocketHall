"""Put the PDF samples before an AI judge, and check the judge before its answers are kept.

1. bundle: describes and draws every sample, mixed with the faulty and good files of pdf_judge_exam.py under
   names that tell nothing, in one folder for each judge. The key stays outside those folders.
2. A fresh AI judge reads each batch folder with e2e/a11y/pdf_judge_prompt.md and writes its answers.
3. score: keeps a judge's answers for a criterion only when it failed every faulty file for that criterion.

Run both through e2e/a11y/tools/pdf-in-docker.sh, which has the libraries. See e2e/a11y/PDF_TESTING.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import tempfile
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
PROMPT = ROOT / "e2e/a11y/pdf_judge_prompt.md"
ANSWERS = ROOT / "e2e/a11y/pdf_answers.json"
CRITERIA = ("1.1.1", "1.3.1", "1.3.2", "1.3.3", "1.4.1", "1.4.4", "1.4.5", "1.4.11", "2.4.2", "2.4.4", "2.4.6", "2.5.8", "3.1.1", "3.1.2")


def bundle(samples: pathlib.Path, out: pathlib.Path, batches: int, seed: int) -> None:
    import pdf_judge_exam as exam
    import pdf_judge_materials as materials

    with tempfile.TemporaryDirectory() as made:
        exam.write(pathlib.Path(made))
        planted = {name: (criterion, good) for name, criterion, good, _ in exam.files()}
        real = sorted(samples.glob("*.pdf"))
        if not real:
            raise SystemExit(f"No PDFs in {samples}")
        # Every judge gets the whole exam, so that each is checked on every criterion.
        work = [[(path, None) for path in real[number::batches]] for number in range(batches)]
        for batch in work:
            batch += [(pathlib.Path(made) / f"{name}.pdf", truth) for name, truth in planted.items()]
        prompt = PROMPT.read_text(encoding="utf-8").split("\n---\n", 1)[1].lstrip()
        key: dict[str, Any] = {}
        for number, batch in enumerate(work, 1):
            folder = out / f"batch{number}"
            folder.mkdir(parents=True, exist_ok=True)
            # An order that says nothing about which files are planted, and is the same for the same seed
            batch.sort(key=lambda item: hashlib.sha256(f"{seed} {number} {item[0].name}".encode()).digest())
            (folder / "instructions.md").write_text(prompt, encoding="utf-8")
            for position, (path, truth) in enumerate(batch, 1):
                name = f"doc{position:02d}"
                said = materials.describe(path)
                (folder / f"{name}.txt").write_text(said, encoding="utf-8")
                materials.draw(path, folder, name)
                key[f"batch{number}/{name}"] = (
                    {"planted": truth[0], "good": truth[1], "file": path.stem} if truth
                    else {"sample": path.name, "fingerprint": materials.fingerprint(path)}
                )
    (out / "key.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {batches} batch folders and key.json to {out}")


def score(key: dict[str, Any], answers: dict[str, dict[str, Any]], way: str, criteria: tuple[str, ...]) -> dict[str, Any]:
    """``answers`` is by batch name. A criterion's answers from one judge count only if it caught every planted fault."""
    kept: dict[str, Any] = {}
    exams = []
    for batch, said in sorted(answers.items()):
        items = {name.split("/")[1]: entry for name, entry in key.items() if name.startswith(f"{batch}/")}
        gaps = [f"{name} {c}" for name in items for c in criteria if c not in said.get(name, {})]
        if gaps:
            raise ValueError(f"{batch} did not answer: {', '.join(gaps[:5])} ({len(gaps)} in all)")
        for criterion in criteria:
            faulty = [n for n, e in items.items() if e.get("planted") == criterion and not e["good"]]
            good = [n for n, e in items.items() if e.get("planted") == criterion and e["good"]]
            missed = [items[n]["file"] for n in faulty if said[n][criterion]["pass"]]
            refused = [items[n]["file"] for n in good if not said[n][criterion]["pass"]]
            counts = bool(faulty) and not missed
            exams.append({"batch": batch, "criterion": criterion, "faulty": len(faulty), "missed": missed,
                          "good": len(good), "good_refused": refused, "counts": counts})
            if not counts:
                continue
            for name, entry in items.items():
                if "sample" in entry:
                    row = kept.setdefault(entry["fingerprint"], {"sample": entry["sample"], way: {}})
                    verdict = said[name][criterion]
                    # Two samples can say the same thing. A failure of either stands.
                    if row[way].get(criterion, {}).get("pass", True):
                        row[way][criterion] = {"pass": bool(verdict["pass"]), **({} if verdict["pass"] else {"why": verdict["why"]})}
                    if verdict.get("viewer"):
                        row.setdefault("viewer_limits", {})[criterion] = verdict["viewer"]
    return {"answers": kept, "exam": exams}


def save(found: dict[str, Any], way: str, judge: str, day: str, path: pathlib.Path = ANSWERS, **more: str) -> None:
    """Replaces what was saved for this way of testing, and leaves the other way alone."""
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"answers": {}, "rounds": {}}
    mine = (way, "viewer_limits") if way == "voiceover" else (way,)
    answers = {mark: {k: v for k, v in row.items() if k not in mine} for mark, row in saved["answers"].items()}
    for mark, row in found["answers"].items():
        answers.setdefault(mark, {"sample": row["sample"]}).update(row)
    saved["answers"] = {mark: row for mark, row in sorted(answers.items(), key=lambda item: item[1]["sample"]) if len(row) > 1}
    saved["rounds"][way] = {"judge": judge, "date": day, **more, "exam": found["exam"]}
    path.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("bundle")
    make.add_argument("samples", type=pathlib.Path)
    make.add_argument("out", type=pathlib.Path)
    make.add_argument("--batches", type=int, default=3)
    make.add_argument("--seed", type=int, default=1)
    mark = commands.add_parser("score")
    mark.add_argument("out", type=pathlib.Path, help="the folder bundle wrote, with an answers.json in each batch folder")
    mark.add_argument("--judge", required=True, help='the model, such as "Claude Opus 5.6"')
    mark.add_argument("--date", required=True)
    mark.add_argument("--heard", help='for what VoiceOver said: the screen reader and viewers, in words. Scores bundle-heard answers')
    heard = commands.add_parser("bundle-heard")
    heard.add_argument("recording", type=pathlib.Path, help="the folder record.sh wrote, with the files VoiceOver read in samples/")
    heard.add_argument("out", type=pathlib.Path)
    heard.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    if args.command == "bundle-heard":
        import pdf_judge_heard

        pdf_judge_heard.bundle(args.recording / "samples", args.out, args.seed)
        return
    if args.command == "bundle":
        bundle(args.samples, args.out, args.batches, args.seed)
        return
    key = json.loads((args.out / "key.json").read_text(encoding="utf-8"))
    answers = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in args.out.glob("batch*/answers.json")}
    missing = sorted({name.split("/")[0] for name in key} - set(answers))
    if missing:
        raise SystemExit(f"No answers yet from: {', '.join(missing)}")
    way = "voiceover" if args.heard else "judge"
    found = score(key, answers, way, ("1.3.1", "1.3.2", "4.1.2") if args.heard else CRITERIA)
    if not found["answers"]:
        raise SystemExit("No answer counts: every judge missed a planted fault. The saved answers are left as they were.")
    save(found, way, args.judge, args.date, **({"heard": args.heard} if args.heard else {}))
    for row in found["exam"]:
        if row["missed"] or row["good_refused"]:
            print(f"{row['batch']} {row['criterion']}: missed {row['missed']}, refused good {row['good_refused']}, counts: {row['counts']}")
    failed = [(row["sample"], c, v["why"]) for row in found["answers"].values() for c, v in row[way].items() if not v["pass"]]
    print(f"{len(found['answers'])} samples answered, {len(failed)} failures")
    for sample, criterion, why in sorted(failed):
        print(f"  {sample} {criterion}: {why}")


if __name__ == "__main__":
    main()
