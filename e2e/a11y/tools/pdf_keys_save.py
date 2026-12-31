"""Keep what the keyboard runs found, for the results in pdf_a11y_results.py.

usage: e2e/a11y/tools/pdf-in-docker.sh <workdir> pdf_keys_save.py /work/<samples> /work/<run> --date <day>
<run> holds chromium/, firefox/, chromium-planted/ and firefox-planted/, each with the results.json that
e2e/pdf-keys/run.sh wrote. A viewer's answers for a criterion count only if it failed every file planted
for that criterion (planted.py says which viewers must, for each). A sample passes when every viewer counted and none found a fault.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
ANSWERS = ROOT / "e2e/a11y/pdf_keyboard_answers.json"
VIEWERS = ("chromium", "firefox")


def verdicts(samples: pathlib.Path, said: dict, counts: set, criteria: list[str]) -> tuple[dict, int]:
    """Each sample's answers, and how many samples have one for every criterion."""
    import pdf_judge_materials as materials

    answers, complete = {}, 0
    for path in sorted(samples.glob("*.pdf")):
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        runs = {viewer: said[viewer].get(path.stem, {}) for viewer in VIEWERS}
        row = {}
        for criterion in criteria:
            # Every viewer must have tried this very file, and have passed the planted files
            if any((v, criterion) not in counts or r.get("sha256") != sha or "problems" not in r for v, r in runs.items()):
                continue
            why = [f"{v}: {problem}" for v, r in runs.items() for problem in r["problems"][criterion]]
            row[criterion] = {"pass": not why, **({"why": "; ".join(why)} if why else {})}
        complete += len(row) == len(criteria)
        if row:
            mark = materials.fingerprint(path)
            before = answers.get(mark, {}).get("keyboard", {})
            # A failure of either of two samples that say the same stands
            row = {**row, **{c: verdict for c, verdict in before.items() if not verdict["pass"]}}
            answers[mark] = {"sample": path.name, "keyboard": row}
    return answers, complete


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("samples", type=pathlib.Path)
    parser.add_argument("run", type=pathlib.Path)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    sys.path += [str(ROOT / "e2e/a11y/tools"), str(ROOT / "e2e/pdf-keys"), str(ROOT), str(ROOT / "api")]
    from app.pdf import check as _load_first  # noqa: F401
    from planted import CONTROLS, PLANTED, PROVEN_IN

    said = {name: json.loads((args.run / name / "results.json").read_text())
            for viewer in VIEWERS for name in (viewer, f"{viewer}-planted")}
    criteria = sorted({c for several in PLANTED.values() for c in several})
    exam, counts = [], set()
    for criterion in criteria:
        for viewer in VIEWERS:
            faulty = [name for name, several in PLANTED.items() if criterion in several and viewer in PROVEN_IN.get(name, VIEWERS)]
            planted = said[f"{viewer}-planted"]
            missed = [name for name in faulty if not planted.get(name, {}).get("problems", {}).get(criterion)] or ([] if faulty else ["nothing planted"])
            # A control that fails, or was not run, says the planted files prove nothing
            missed += [name for name, several in CONTROLS.items() if criterion in several
                       and planted.get(name, {}).get("problems", {}).get(criterion) != []]
            exam.append({"viewer": viewer, "criterion": criterion, "faulty": len(faulty), "missed": missed})
            if not missed:
                counts.add((viewer, criterion))
    answers, complete = verdicts(args.samples, said, counts, criteria)
    saved = {"answers": answers, "rounds": {"keyboard": {"date": args.date, "viewers": list(VIEWERS), "exam": exam}}}
    ANSWERS.write_text(json.dumps(saved, indent=1) + "\n", encoding="utf-8")
    for row in exam:
        print(f"{row['viewer']} {row['criterion']}: {'counts' if not row['missed'] else 'MISSED ' + ', '.join(row['missed'])}")
    failed = [(a["sample"], c, v["why"]) for a in answers.values() for c, v in a["keyboard"].items() if not v["pass"]]
    print(f"{len(answers)} samples answered, {len(failed)} failures")
    for sample, criterion, why in failed:
        print(f"  {sample} {criterion}: {why}")
    total = len(list(args.samples.glob("*.pdf")))
    if any(row["missed"] for row in exam) or complete < total:
        raise SystemExit(f"Not fully tested: {complete} of {total} samples have all {len(criteria)} criteria. See above.")


if __name__ == "__main__":
    main()
