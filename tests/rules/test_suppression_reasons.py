"""Keeps a lint or type check in api/app from being switched off without saying why.

A `noqa` or `type: ignore` comment is for code that is right as it stands. It names the rule it excuses and
gives the reason on the same line:

    value = thing()  # noqa: S603 - why the code is right
    value = thing()  # type: ignore[attr-defined]  # why the code is right

Fix the code where that can be done instead.
"""

import io
import re
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Also catches the forms that switch checks off for a whole file, which are never accepted.
_SUPPRESSION = re.compile(r"\bnoqa\b|\btype:\s*ignore\b|#\s*mypy:|\bno_type_check\b", re.IGNORECASE)
# A reason is at least two words.
_REASON = r"[A-Za-z_`]\S*\s+\S.*"
_EXPLAINED = (
    re.compile(rf"#\s*noqa: [A-Z]+\d+(?:, ?[A-Z]+\d+)* - {_REASON}"),
    re.compile(rf"#\s*type: ignore\[[a-z-]+(?:, ?[a-z-]+)*\]\s+# {_REASON}"),
)


def _unexplained(source: str) -> list[int]:
    """The numbers of the lines that switch a check off without naming it and giving a reason."""
    found = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT or not _SUPPRESSION.search(token.string):
            continue
        rest = token.string
        for explained in _EXPLAINED:
            rest = explained.sub("", rest, count=1)
        # Nothing may be left over, such as a second, bare suppression ahead of the explained one.
        if _SUPPRESSION.search(rest) or re.match(r"#\s*(?:ruff|flake8|mypy):", token.string, re.IGNORECASE):
            found.append(token.start[0])
    return found


def test_every_suppression_in_the_application_says_why():
    bare = [
        f"{path.relative_to(ROOT).as_posix()}:{line}"
        for path in sorted((ROOT / "api" / "app").rglob("*.py"))
        for line in _unexplained(path.read_text(encoding="utf-8"))
    ]
    assert not bare, "Fix the code, or name the rule and give the reason on the same line:\n" + "\n".join(bare)


def test_what_counts_as_explained():
    explained = (
        "x = f()  # noqa: S603 - our own script\n"
        "x = f()  # noqa: S603, S607 - found on PATH\n"
        "import y  # type: ignore[import-untyped]  # ships no type information\n"
        'text = "# noqa"\n'
    )
    assert _unexplained(explained) == []
    for line in (
        "x = f()  # noqa",
        "x = f()  # noqa: S603",
        "x = f()  # noqa - our own script",
        "x = f()  # noqa: S603 - ok",
        "x = f()  # type: ignore",
        "x = f()  # type: ignore[assignment]",
        "x = f()  # type: ignore  # our own script",
        "# ruff: noqa: S603 - our own script",
        "# flake8: noqa: S603 - our own script",
        "# mypy: ignore-errors",
        "x = f()  # noqa  # noqa: S603 - our own script",
    ):
        assert _unexplained(line + "\n") == [1], line
