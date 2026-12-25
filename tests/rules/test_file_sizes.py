"""Keeps source files small enough to read.

A new file may be at most LIMIT lines. Files that were already longer are listed in long_files.txt with their
length; they may shrink, but not grow.
"""

from pathlib import Path

LIMIT = 600
ROOT = Path(__file__).resolve().parents[2]
LONG_FILES = Path(__file__).with_name("long_files.txt")


def _is_test(path: Path) -> bool:
    return "__tests__" in path.parts or ".test." in path.name or path.relative_to(ROOT).parts[:3] == ("web", "src", "test")


def _lengths() -> dict[str, int]:
    found = [*(ROOT / "api" / "app").rglob("*.py")]
    found += [p for p in (ROOT / "web" / "src").rglob("*") if p.suffix in {".js", ".jsx", ".ts", ".tsx"}]
    return {
        p.relative_to(ROOT).as_posix(): len(p.read_text(encoding="utf-8").splitlines())
        for p in found
        if not _is_test(p)
    }


def _recorded() -> dict[str, int]:
    lines = LONG_FILES.read_text(encoding="utf-8").splitlines()
    return {path: int(length) for path, length in (line.split() for line in lines if line and line[0] != "#")}


def test_no_file_grows_past_its_limit():
    recorded = _recorded()
    too_long = [
        f"{path}: {length} lines, limit {recorded.get(path, LIMIT)}"
        for path, length in sorted(_lengths().items())
        if length > recorded.get(path, LIMIT)
    ]
    assert not too_long, "Split these files; do not raise a number in long_files.txt:\n" + "\n".join(too_long)


def test_the_list_of_long_files_only_holds_long_files():
    lengths = _lengths()
    stale = sorted(path for path in _recorded() if lengths.get(path, 0) <= LIMIT)
    assert not stale, "Remove these from long_files.txt, they are no longer long:\n" + "\n".join(stale)
