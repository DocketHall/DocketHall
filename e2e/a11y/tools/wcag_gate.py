"""Says whether the saved WCAG results, web and PDF, are good enough to release this commit. Needs no AI, browser or VM.

    e2e/a11y/tools/wcag-run.sh all --check

Results are for the commit being released when the files they came from have not changed since. So the run saves a hash
of those files in e2e/a11y/release_record.json, and this compares it. A commit's own number would not do: saving the
results makes a new commit, and a squashed merge makes another.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable
from fnmatch import fnmatchcase
import hashlib
import json
import pathlib
import subprocess
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
RECORD = "e2e/a11y/release_record.json"
PAGES = "api/app/modules/communications/pages"
GOOD = {"Passed", "Does not apply", "No test"}  # the Matterhorn Protocol itself gives two conditions no test

# What each part's results come from. A pattern's * also matches "/". A step that saves its own answers or recordings
# adds that file to "evidence": the run changes it, so it is compared as it was when the results were published.
PARTS: dict[str, dict[str, Any]] = {
    "web": {
        "code": ["api/*", "web/*", "e2e/a11y/*", "e2e/specs/*wcag*", "e2e/fixtures/*", "e2e/package*.json", "e2e/playwright.config.js",
                 "e2e/voiceover/*", "e2e/a11y/tools/generate_a11y_evidence.py"],
        "not": ["e2e/a11y/pdf*", "e2e/a11y/matterhorn/*", "e2e/a11y/tools/[!g]*", "e2e/a11y/tools/generate_pdf*",
                "e2e/voiceover/pdf/*", "e2e/voiceover/run-pdf-in-vm.sh"],
        "evidence": ["e2e/a11y/answers.json", "e2e/a11y/judges.json", "e2e/voiceover/results.json"],
        "published": f"{PAGES}/accessibility_results.json",
        "criteria": "e2e/a11y/criteria.json",
    },
    "pdf": {
        "code": ["api/*", "e2e/a11y/criteria.json", "e2e/a11y/pdf*", "e2e/a11y/checks.js", "e2e/package*.json", "e2e/voiceover/pdf/*", "e2e/voiceover/run-pdf-in-vm.sh",
                 "e2e/voiceover/speech.js", "e2e/a11y/tools/*pdf*", "e2e/a11y/tools/generate_a11y_evidence.py", "tests/support/*",
                 "tests/features/documents/test_every_kind_of_generated_pdf.py", "e2e/pdf-keys/*"],
        "not": ["*matterhorn*"],
        "evidence": ["e2e/a11y/pdf*_answers.json", "e2e/voiceover/pdf/heard/*"],
        "published": f"{PAGES}/pdf_accessibility_results.json",
        "criteria": "e2e/a11y/pdf_criteria.json",
    },
}
# VoiceOver hears whole tasks in the app, so its run is good only for the app and tests it was made with.
PARTS["voiceover"] = {
    "code": ["api/*", "web/*", "e2e/voiceover/*", "e2e/a11y/sample.sql"],
    "not": PARTS["web"]["not"], "evidence": ["e2e/voiceover/results.json"], "published": "", "criteria": "",
}
# The Matterhorn Protocol's conditions, for the same PDFs. A run and a check of the PDFs hold this part too.
PARTS["matterhorn"] = {
    "code": ["api/*", "e2e/a11y/criteria.json", "e2e/a11y/matterhorn/*", "e2e/a11y/pdf_criteria.json", "e2e/a11y/tools/*matterhorn*", "e2e/a11y/tools/make-pdf-samples.sh",
             "e2e/a11y/tools/*pdf_*.py", "e2e/a11y/tools/pdf-in-docker.sh", "tests/support/*", "tests/features/documents/test_every_kind_of_generated_pdf.py"],
    "not": [], "evidence": ["e2e/a11y/matterhorn/answers.json", "e2e/a11y/matterhorn/RESULTS.md"],
    "published": "e2e/a11y/matterhorn/results.json", "criteria": "e2e/a11y/matterhorn/conditions.json",
}
WITH = {"web": ["voiceover"], "pdf": ["matterhorn"]}
# Made by a run, or not part of what is tested
NEVER = [RECORD, f"{PAGES}/*accessibility_results.json", "*/README.md", "*/RUNNING.md", "*/PDF_TESTING.md", "web/src/*.test.*", "web/src/test/*"]


def _match(name: str, patterns: Iterable[str]) -> bool:
    return any(fnmatchcase(name, pattern) for pattern in patterns)


def is_code(name: str, part: str) -> bool:
    rule = PARTS[part]
    everyones = [pattern for other in PARTS.values() for pattern in (*other["evidence"], other["published"])]
    return _match(name, rule["code"]) and not _match(name, [*rule["not"], *NEVER, *everyones])


def _git(root: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def files(root: pathlib.Path) -> list[str]:
    """Every file git holds or would add."""
    return sorted(set(filter(None, _git(root, "ls-files", "-z", "-co", "--exclude-standard").split("\0"))))


def changed(root: pathlib.Path) -> list[str]:
    """Files that differ from the last commit, new ones too."""
    entries = _git(root, "status", "--porcelain", "-z", "--untracked-files=all", "--no-renames").split("\0")
    return [entry[3:] for entry in entries if entry]


def _hash(root: pathlib.Path, names: Iterable[str]) -> str:
    total = hashlib.sha256()
    for name in names:
        path = root / name
        if path.is_file():
            total.update(f"{name}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return total.hexdigest()[:16]


def code_hash(root: pathlib.Path, part: str) -> str:
    return _hash(root, [name for name in files(root) if is_code(name, part)])


def evidence_hash(root: pathlib.Path, part: str) -> str:
    rule = PARTS[part]
    return _hash(root, [name for name in files(root) if _match(name, rule["evidence"]) or name == rule["published"]])


def load_record(root: pathlib.Path) -> dict[str, Any]:
    path = root / RECORD
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_record(root: pathlib.Path, part: str, date: str) -> None:
    record = load_record(root)
    record[part] = {
        "commit": _git(root, "rev-parse", "--short=8", "HEAD").strip(), "date": date,
        "code": code_hash(root, part), "evidence": evidence_hash(root, part),
    }
    (root / RECORD).write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def is_current(root: pathlib.Path, part: str) -> bool:
    saved = load_record(root).get(part, {})
    return (saved.get("code"), saved.get("evidence")) == (code_hash(root, part), evidence_hash(root, part))


def not_passed(root: pathlib.Path, part: str) -> list[str]:
    """Each criterion that is neither "Passed" nor "Does not apply", with why."""
    rule = PARTS[part]
    saved = json.loads((root / rule["published"]).read_text(encoding="utf-8"))
    asked = json.loads((root / rule["criteria"]).read_text(encoding="utf-8"))
    wanted = set(asked["criteria"]) if isinstance(asked, dict) else {c["id"] for c in asked}
    problems = [f"{number}: has no saved result" for number in sorted(wanted - {row["id"] for row in saved["criteria"]})]
    names = {kind["id"]: kind["name"] for kind in saved.get("kinds", [])}
    for row in saved["criteria"]:
        results = row.get("results") or {"": row["result"]}
        for result in sorted(set(results.values()) - GOOD):
            where = [names[kind] for kind, value in results.items() if value == result and kind]
            some = f" for {', '.join(where)}" if where and len(where) < len(results) else ""
            problems.append(f"{row['id']} {row['title']}: {result}{some}. {row['note']}".rstrip())
        if not results:
            problems.append(f"{row['id']} {row['title']}: has no saved result")
    return problems


def out_of_date(root: pathlib.Path, part: str) -> list[str]:
    saved = load_record(root).get(part)
    what = {"web": "The web results", "pdf": "The PDF results", "voiceover": "The VoiceOver run on the web pages",
            "matterhorn": "The Matterhorn results"}[part]
    if not saved:
        return [f"{what} have no record of a full run."] if part != "voiceover" else [f"{what} has no record."]
    problems = []
    if saved["code"] != code_hash(root, part):
        problems.append(f"{what} came from commit {saved['commit']} ({saved['date']}). What they test has changed since.")
    if saved["evidence"] != evidence_hash(root, part):
        problems.append(f"{what}, answers or recordings were changed after the run at commit {saved['commit']} that made them.")
    return problems


def check(root: pathlib.Path, parts: Iterable[str], uncommitted: bool = True) -> list[str]:
    """What stands in the way of a release. An empty list means nothing does."""
    problems = []
    dirty = changed(root) if uncommitted else []
    if dirty:
        problems.append(f"There are uncommitted changes: {', '.join(dirty[:5])}{f' and {len(dirty) - 5} more' if len(dirty) > 5 else ''}")
    for part in parts:
        problems += [f"[{part}] {p}" for p in (*out_of_date(root, part), *(old for other in WITH.get(part, []) for old in out_of_date(root, other)))]
        problems += [f"[{other}] {p}" for other in (part, *WITH.get(part, [])) if PARTS[other]["criteria"] for p in not_passed(root, other)]
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("check", "results", "code", "record", "current", "unclean"))
    parser.add_argument("part", choices=("web", "pdf", "all", "voiceover", "matterhorn"))
    parser.add_argument("--date", default="")
    args = parser.parse_args()
    parts = ("web", "pdf") if args.part == "all" else (args.part,)
    if args.command == "code":
        print(code_hash(ROOT, args.part))
    elif args.command == "record":
        save_record(ROOT, args.part, args.date)
    elif args.command == "current":
        return 0 if is_current(ROOT, args.part) else 1
    elif args.command == "unclean":
        print("\n".join(name for name in changed(ROOT) if any(is_code(name, part) for part in (*parts, *(other for one in parts for other in WITH.get(one, []))))))
    else:
        problems = check(ROOT, parts, uncommitted=args.command == "check")
        if problems:
            print("NOT READY TO RELEASE. Failing or out of date:")
            print("\n".join(f"  - {problem}" for problem in problems))
            return 1
        also = " So did every condition of the Matterhorn Protocol that has a test." if "pdf" in parts else ""
        print(f"Every WCAG criterion passed or does not apply ({' and '.join(parts)}), for the files as they are now.{also}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
