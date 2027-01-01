"""Starts a fresh AI judge for each batch folder of a bundle, through Claude Code without a screen (`claude -p`).

A judge sees only its own folder. It has no memory, no settings, no shell and no network tools, and Claude Code refuses
to let it read or write outside that folder, so it cannot open the key beside it.

    python3 e2e/a11y/tools/wcag_judges.py run <bundle>             start the judges that have not answered yet
    python3 e2e/a11y/tools/wcag_judges.py run <bundle> --no-ai     only say what is left, for a person or another agent
    python3 e2e/a11y/tools/wcag_judges.py names <bundle>           who judged

The model is WCAG_JUDGE_MODEL, by its full id. WCAG_JUDGE_JOBS is how many run at once (3).
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import pathlib
import re
import subprocess
import time
from typing import Any

MODEL = "claude-opus-5-6"
WORDS = "Read instructions.md in {folder} and do what it says. Read and write only inside that folder."
LIMIT = 90 * 60  # seconds for one judge
FLAGS = [
    "--restricted", "--safe-mode", "--strict-mcp-config", "--tools", "Read,Write,Edit,Glob", "--permission-mode", "acceptEdits",
    "--permission-prompts", "none", "--no-session-persistence", "--output-format", "json",
]
# Set when this runs inside another Claude Code session. A judge must not join that session.
SESSION = re.compile(r"^(CLAUDECODE|AI_AGENT|CLAUDE_PID|CLAUDE_EFFORT|CLAUDE_CODE_(SESSION|CHILD|MESSAGING|BRIDGE|ENTRYPOINT|STARTER)\w*)$")


def display_name(model: str) -> str:
    """"claude-opus-5-6" as people write it: "Claude Opus 5.6"."""
    found = re.fullmatch(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?", model)
    if not found:
        raise SystemExit(f"WCAG_JUDGE_MODEL must be a model's full id, such as {MODEL}, not {model}: the results name it.")
    return f"Claude {found[1].capitalize()} {'.'.join(filter(None, found.groups()[1:]))}"


def answered(folder: pathlib.Path) -> bool:
    try:
        said = json.loads((folder / "answers.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(said, dict) and bool(said)


def batches(bundle: pathlib.Path) -> list[pathlib.Path]:
    return sorted((path for path in bundle.glob("batch*") if path.is_dir()), key=lambda path: int(path.name[5:]))


def judged_by(bundle: pathlib.Path) -> dict[str, Any]:
    path = bundle / "judged_by.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def ask(folder: pathlib.Path, model: str) -> dict[str, Any]:
    """Run one judge to its end. Its answers count only if it finished without an error."""
    started = time.monotonic()
    env = {name: value for name, value in os.environ.items() if not SESSION.match(name)}
    command = ["claude", "-p", WORDS.format(folder=folder), "--model", model, *FLAGS]
    try:
        ran = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=LIMIT)
        log = ran.stdout or ran.stderr
        said = json.loads(ran.stdout)
        error = said.get("result") or said.get("subtype") if said.get("is_error") or ran.returncode else ""
        if not error and model not in said.get("modelUsage", {}):
            error = f"another model answered: {', '.join(said.get('modelUsage', {}))}"
    except subprocess.TimeoutExpired:
        log, said, error = "", {}, f"it had not finished after {LIMIT // 60} minutes"
    except ValueError:
        said, error = {}, (ran.stderr or ran.stdout).strip()[:300] or "it said nothing"
    folder.with_name(f"{folder.name}.log.json").write_text(log, encoding="utf-8")
    if not error and not answered(folder):
        error = "it wrote no answers.json that can be read"
    if error and (folder / "answers.json").exists():
        (folder / "answers.json").replace(folder.with_name(f"{folder.name}.refused.json"))
    return {"error": error, "minutes": round((time.monotonic() - started) / 60, 1), "cost_usd": round(said.get("total_cost_usd") or 0, 2)}


def run(bundle: pathlib.Path, no_ai: bool) -> int:
    bundle = bundle.resolve()
    left = [folder for folder in batches(bundle) if not answered(folder)]
    if not left:
        return 0
    if no_ai:
        print(f"{len(left)} folder(s) wait for a judge. Give each to a new AI agent that has not seen this repository, or to a person, with only these words:")
        print("\n".join(f"  {WORDS.format(folder=folder)}" for folder in left))
        print('Then run the same command again, with WCAG_JUDGED_BY="<who judged>", such as "Claude Opus 5.6".')
        return 4
    model = os.environ.get("WCAG_JUDGE_MODEL") or MODEL
    name = display_name(model)
    jobs = int(os.environ.get("WCAG_JUDGE_JOBS") or 3)
    print(f"Starting {len(left)} AI judge(s): {name} ({model}), at most {jobs} at once.", flush=True)
    done, failed = judged_by(bundle), 0
    with ThreadPoolExecutor(jobs) as pool:
        for folder, result in zip(left, pool.map(lambda folder: ask(folder, model), left), strict=True):
            print(f"  {folder.name}: {result['error'] or 'answered'} ({result['minutes']} minutes, ${result['cost_usd']:.2f} at list price)", flush=True)
            if result.pop("error"):
                failed += 1
            else:
                done[folder.name] = {"judge": name, "model": model, **result}
                (bundle / "judged_by.json").write_text(json.dumps(done, indent=1) + "\n", encoding="utf-8")
    if failed:
        print(f"{failed} judge(s) did not finish. Run the same command again: it starts only those.")
    return 1 if failed else 0


def names(bundle: pathlib.Path) -> str:
    """Who judged this bundle. Answers written outside `run` need WCAG_JUDGED_BY."""
    known = judged_by(bundle)
    found = [known.get(folder.name, {}).get("judge") or os.environ.get("WCAG_JUDGED_BY", "") for folder in batches(bundle)]
    if not all(found):
        raise SystemExit('Say who judged: set WCAG_JUDGED_BY, such as "Claude Opus 5.6".')
    return " and ".join(dict.fromkeys(found))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("run", "names"))
    parser.add_argument("bundle", type=pathlib.Path)
    parser.add_argument("--no-ai", action="store_true")
    args = parser.parse_args()
    if args.command == "names":
        print(names(args.bundle))
        return 0
    return run(args.bundle, args.no_ai)


if __name__ == "__main__":
    raise SystemExit(main())
