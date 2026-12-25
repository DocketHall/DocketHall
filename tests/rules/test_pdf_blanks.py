"""A blank to sign on a generated PDF is a ruled line, never a row of underscores, which screen readers read aloud."""
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "api" / "app"


def test_no_blank_is_drawn_with_underscores():
    found = [
        f"{path.relative_to(APP)}: {line.strip()}"
        for path in sorted(APP.rglob("*.py"))
        for line in path.read_text().splitlines()
        if re.search(r"_{6,}", line)
    ]
    assert found == [], "Use pdf/lists.py blank() for a line to write on"
