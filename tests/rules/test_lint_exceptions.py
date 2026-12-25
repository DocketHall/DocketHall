"""Keeps the size and complexity limits from being excused away.

Functions that were already over a limit are counted per file in lint_exceptions.json. A count may go down,
and the list is then updated to match; it may not go up, and no file may be added.

The React hooks dependency rule has no list at all: nothing in web/src may be excused from it.
"""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECORDED = Path(__file__).with_name("lint_exceptions.json")
_RUFF_LIMITS = ("C901", "PLR0912", "PLR0915")
_WEB_LIMITS = ("complexity", "max-lines-per-function")
_NOQA = re.compile(r"#\s*(?:ruff:\s*|flake8:\s*)?noqa(?P<codes>:[^#]*)?", re.IGNORECASE)
_DISABLE = re.compile(r"eslint-disable[\w-]*(?P<rules>[^\n*]*)")
_HOOK_DEPS = "react-hooks/exhaustive-deps"


def _excuses_a_python_limit(line: str) -> bool:
    found = _NOQA.search(line)
    # A bare noqa excuses every rule, the limits among them.
    return bool(found) and (not found["codes"] or any(code in found["codes"] for code in _RUFF_LIMITS))


def _excuses_a_web_limit(line: str) -> bool:
    found = _DISABLE.search(line)
    if not found:
        return False
    rules = found["rules"].split("--")[0].strip()
    return not rules or any(rule in re.split(r"[,\s]+", rules) for rule in _WEB_LIMITS)


def _current() -> dict[str, int]:
    counts: dict[str, int] = {}
    for folder, suffixes, excuses in (
        ("api/app", {".py"}, _excuses_a_python_limit),
        ("web/src", {".js", ".jsx", ".ts", ".tsx"}, _excuses_a_web_limit),
    ):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in suffixes:
                count = sum(map(excuses, path.read_text(encoding="utf-8").splitlines()))
                if count:
                    counts[path.relative_to(ROOT).as_posix()] = count
    suppressed = json.loads((ROOT / "web" / "eslint-suppressions.json").read_text(encoding="utf-8"))
    for path, rules in suppressed.items():
        count = sum(rules[rule]["count"] for rule in _WEB_LIMITS if rule in rules)
        if count:
            key = f"web/{path}"
            counts[key] = counts.get(key, 0) + count
    return counts


def test_no_new_exceptions_to_the_size_and_complexity_limits():
    recorded = json.loads(RECORDED.read_text(encoding="utf-8"))
    current = _current()
    added = [
        f"{path}: {count}, recorded {recorded.get(path, 0)}"
        for path, count in sorted(current.items())
        if count > recorded.get(path, 0)
    ]
    assert not added, "Split the function; do not excuse it from the limit:\n" + "\n".join(added)


def test_the_recorded_exceptions_are_still_there():
    recorded = json.loads(RECORDED.read_text(encoding="utf-8"))
    current = _current()
    gone = [
        f"{path}: {current.get(path, 0)}, recorded {count}"
        for path, count in sorted(recorded.items())
        if current.get(path, 0) < count
    ]
    assert not gone, "Lower these in lint_exceptions.json:\n" + "\n".join(gone)


def test_the_limits_are_not_switched_off_in_the_settings():
    ruff = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["ruff"]["lint"]
    ignored = [*ruff.get("ignore", []), *(code for codes in ruff.get("per-file-ignores", {}).values() for code in codes)]
    assert set(_RUFF_LIMITS) <= set(ruff["select"])
    assert not set(ignored) & {*_RUFF_LIMITS, "C90", "C9", "C", "PL", "PLR"}


def test_nothing_is_excused_from_the_hook_dependency_rule():
    # Any mention counts, which also catches a disable list split over lines and an inline "off" setting.
    # A disable comment that names no rule is counted as an exception to the limits above.
    named = [
        path.relative_to(ROOT).as_posix()
        for path in sorted((ROOT / "web" / "src").rglob("*"))
        if path.suffix in {".js", ".jsx", ".ts", ".tsx"} and _HOOK_DEPS in path.read_text(encoding="utf-8")
    ]
    suppressed = json.loads((ROOT / "web" / "eslint-suppressions.json").read_text(encoding="utf-8"))
    named += [f"web/eslint-suppressions.json: {path}" for path, rules in suppressed.items() if _HOOK_DEPS in rules]
    assert not named, f"Fix the dependencies; do not excuse them from {_HOOK_DEPS}:\n" + "\n".join(named)

    settings = (ROOT / "web" / "eslint.config.js").read_text(encoding="utf-8")
    assert re.findall(rf"'{_HOOK_DEPS}':\s*([^,\n]+)", settings) == ["'error'"]
