"""One text of what VoiceOver said for each sample, put together from the recording's folders.

The recording has preview/, safari/ and chrome/ (one file for each PDF), chrome/table-moves/ and
chrome/code_section-retry/. This drops VoiceOver's spoken hints and lines said twice running, and the table
moves of chrome/*.txt, which came from steps that missed tables. e2e/a11y/PDF_TESTING.md has the commands.

usage: python3 e2e/a11y/tools/pdf_heard_words.py <recording> <outdir>
"""
from __future__ import annotations

import pathlib
import re
import sys

SOURCES = (
    ("Preview", "preview"), ("Safari", "safari"), ("Chrome", "chrome"),
    ("Chrome, table moves", "chrome/table-moves"), ("Chrome, a second try", "chrome/code_section-retry"),
)


# The starts of VoiceOver's hints. Only these: a file's own words may begin "To", as in "To get this in another format".
HINTS = ("You are currently", "To interact with", "To enter ", "To exit ", "To navigate the ", "To choose a menu", "To close the menu")


def tidy(text: str, without_tables: bool = False) -> list[str]:
    kept: list[str] = []
    skipping = False
    for line in text.splitlines():
        if line.startswith("==="):
            skipping = without_tables and "table moves" in line
        if skipping or line.startswith(("file:", "app:", "parts:")):
            continue
        found = re.match(r"(\[[^\]]*\]) ?(.*)", line)
        if found:
            said = " / ".join(part for part in found[2].split(" / ") if not part.startswith(HINTS))
            if not said:
                continue
            line = f"{found[1]} {said}"
        if not kept or kept[-1] != line:
            kept.append(line)
    return kept


def words_of(recording: pathlib.Path, name: str) -> str:
    parts = []
    for title, folder in SOURCES:
        path = recording / folder / f"{name}.txt"
        if path.exists():
            parts += [f"##### {title}", *tidy(path.read_text(encoding="utf-8"), without_tables=folder == "chrome"), ""]
    return "\n".join(parts)


def main() -> None:
    recording, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    names = sorted(path.stem for path in (recording / "preview").glob("*.txt"))
    for name in names:
        (out / f"{name}.txt").write_text(words_of(recording, name), encoding="utf-8")
    print(f"Wrote the words for {len(names)} samples to {out}")


if __name__ == "__main__":
    main()
