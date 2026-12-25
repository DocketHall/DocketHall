"""What the screenshots of mac.sh show: at which stops the document changed, and whether the keys scrolled it.

usage (inside the container): mac_read.py <outdir of mac.sh>
"""
from __future__ import annotations

import json
import pathlib
import sys

from PIL import Image, ImageChops

# The part of the machine's 2048x1536 screen where only the document is, in Preview and in Safari
AREA = {"preview": (440, 190, 1300, 1260), "safari": (20, 210, 1300, 1260)}


def differs(a: pathlib.Path, b: pathlib.Path, area: tuple) -> bool:
    difference = ImageChops.difference(Image.open(a).convert("RGB").crop(area), Image.open(b).convert("RGB").crop(area))
    return difference.convert("L").point(lambda v: 255 if v > 24 else 0).getbbox() is not None


def read(folder: pathlib.Path) -> dict:
    said = {}
    for app, area in AREA.items():
        load = folder / f"{app}-load.png"
        stops = [p.stem.removeprefix(f"{app}-") for p in sorted(folder.glob(f"{app}-tab-*.png")) + sorted(folder.glob(f"{app}-opt-*.png"))
                 if differs(load, p, area)]
        first = folder / f"{app}-scroll-00.png"
        said[app] = {
            "tab_stops_that_changed_the_document": stops,
            "page_down_scrolls": differs(first, folder / f"{app}-scroll-01.png", area),
            "end_scrolls": differs(first, folder / f"{app}-end.png", area),
        }
    return said


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1])
    found = {folder.name: read(folder) for folder in sorted(out.iterdir()) if folder.is_dir()}
    settings = sorted(out.glob("*/settings.txt"))
    found = {"settings": settings[0].read_text().splitlines() if settings else [], "files": found}
    (out / "results.json").write_text(json.dumps(found, indent=1) + "\n")
    print(json.dumps(found, indent=1))
    apps = [(name, app, said) for name, both in found["files"].items() for app, said in both.items()]
    # What the accessibility statement says. A change here means its words must change too.
    wrong = [f"{app} moved in {name} at {said['tab_stops_that_changed_the_document']}: the statement says it reaches no link"
             for name, app, said in apps if said["tab_stops_that_changed_the_document"]]
    wrong += [f"{app} did not scroll {name}" for name, app, said in apps if not (said["page_down_scrolls"] or said["end_scrolls"])]
    if wrong:
        raise SystemExit("\n".join(wrong))
