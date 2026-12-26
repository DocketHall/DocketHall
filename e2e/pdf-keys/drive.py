"""Tab, Shift+Tab, Enter and the scrolling keys through each PDF in one viewer, and say what went wrong.

usage (inside the container, see run.sh): drive.py <viewer> <samples> <out> [name...]
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import statistics
import sys
import time

import numpy as np

import copies
import viewers
from viewers import ASKED, key, settled

CRITERIA = ("2.1.1", "2.1.2", "2.4.3", "2.4.7", "2.4.11")


def relative_light(pixels: np.ndarray) -> np.ndarray:
    part = pixels / 255.0
    part = np.where(part <= 0.04045, part / 12.92, ((part + 0.055) / 1.055) ** 2.4)
    return part @ np.array([0.2126, 0.7152, 0.0722])


def changed(before, after, area) -> dict:
    """What differs in the part of the screen that shows the document."""
    a = np.asarray(before.crop(area), dtype=np.float32)
    b = np.asarray(after.crop(area), dtype=np.float32)
    mask = np.abs(a - b).max(axis=2) > 24
    count = int(mask.sum())
    if not count:
        return {"count": 0, "strong": 0, "box": None}
    high, low = np.maximum(relative_light(a), relative_light(b)), np.minimum(relative_light(a), relative_light(b))
    strong = int((mask & ((high + 0.05) / (low + 0.05) >= 3)).sum())
    ys, xs = np.nonzero(mask)
    return {"count": count, "strong": strong,
            "box": [int(xs.min()) + area[0], int(ys.min()) + area[1], int(xs.max()) + 1 + area[0], int(ys.max()) + 1 + area[1]]}


def has_color(screen, area, color) -> bool:
    pixels = np.asarray(screen.crop(area), dtype=np.int16)
    return int((np.abs(pixels - np.array(color)).max(axis=2) <= 30).sum()) >= 40


def kind_of_stop(viewer, before, after) -> str:
    """"document" if something in the document changed, "viewer" if only the viewer's own controls did."""
    inside = changed(before, after, viewer.area)
    if inside["count"]:
        box, area = inside["box"], viewer.area
        # A frame around the whole view: the document as a whole has the focus
        frame = box[2] - box[0] > 0.6 * (area[2] - area[0]) and box[3] - box[1] > 0.8 * (area[3] - area[1])
        return "whole" if frame and inside["count"] < 0.02 * (area[2] - area[0]) * (area[3] - area[1]) else "document"
    above = (0, 0, 1280, viewer.area[1])
    return "viewer" if changed(before, after, above)["count"] else "nothing"


SEEN: dict = {}  # how the document looked at each stop of the sweep


def tab_to(viewer, file: str, stop: int):
    """Opens the file and presses Tab ``stop`` times.

    A viewer can lose a key pressed while it is busy. Where the sweep saw this stop, the screen must look the same
    again, or the file is opened anew. This asks only where the walk arrived, never what a later key did.
    """
    for _ in range(3):
        base = viewer.open(file)
        key("Tab", stop)
        now = settled()
        if (file, stop) not in SEEN or viewers.same(now.crop(viewer.area), SEEN[file, stop]):
            break
    return base, now


def pressed_enter() -> list[int]:
    ASKED.clear()
    key("Return")
    end = time.time() + 5  # a busy machine can take this long to ask
    while time.time() < end and not ASKED:
        time.sleep(0.1)
    time.sleep(0.3)
    return [int(path[2:]) for path in ASKED if path.startswith("/L")]


def sweep(viewer, name: str, count: int, save: pathlib.Path) -> list[str]:
    """What kind of stop each press of Tab reached, in one copy of the viewer.

    It ends two presses after Tab has gone from the document back to the viewer's controls, or after ``count``.
    """
    last = viewer.open(f"{name}.marked.pdf")
    last.save(save / "load.png")
    kinds: list[str] = []
    after = 0
    for number in range(1, count + 1):
        key("Tab")
        now = settled(limit=2, pause=0.2)
        kinds.append(kind_of_stop(viewer, last, now))
        now.save(save / f"tab-{number:02d}.png")
        SEEN[f"{name}.marked.pdf", number] = now.crop(viewer.area)
        last = now
        inside = any(kind in ("document", "whole") for kind in kinds[:-1])
        after += 1 if inside and (kinds[-1] == "viewer" or after) else 0
        if after == 3:
            break
    return kinds


def leave_by_address(viewer, name: str, stop: int) -> bool:
    """From a stop in the document, the viewer's own key for the address bar, and an address."""
    tab_to(viewer, f"{name}.marked.pdf", stop)
    ASKED.clear()
    viewers.enter_address(f"{copies.SERVER}/left")
    end = time.time() + 10
    while time.time() < end and "/left" not in ASKED:
        time.sleep(0.1)
    return "/left" in ASKED


def ring_of(viewer, name: str, stop: int, base, focused, save: pathlib.Path) -> dict:
    """What the focus adds to the screen at one stop, compared with the same view without it."""
    found = changed(base, focused, viewer.area)
    scrolled = found["count"] > 0.04 * (viewer.area[2] - viewer.area[0]) * (viewer.area[3] - viewer.area[1])
    if scrolled:
        _, again = tab_to(viewer, f"{name}.marked.pdf", stop)
        # The address bar takes the focus, so the mark goes, and the view stays where it was
        for away in viewer.away:
            key(away)
            time.sleep(0.5)
        without = settled()
        without.save(save / f"stop-{stop:02d}-without.png")
        found = changed(without, again, viewer.area)
    return {**found, "scrolled": scrolled}


def scrolled_to(name: str) -> object:
    """The screen after one scrolling key."""
    key(name)
    time.sleep(0.4)
    return settled(limit=3, pause=0.3)


def scroll_on(viewer, screen, look, missing: dict, limit: int):
    """Page Down from this screen until it stops moving the document. Returns the last screen."""
    still = presses = 0
    while missing and still < 2 and presses < limit:
        now = scrolled_to("Page_Down")
        presses += 1
        if viewers.same(now.crop(viewer.area), screen.crop(viewer.area)):
            still += 1
        else:
            look(now)
            still = 0
        screen = now
    return screen


def scroll_check(viewer, name: str, pages: int) -> list[str]:
    """Whether the scrolling keys bring the top and the foot of every page into view."""
    screen = viewer.open(f"{name}.pages.pdf")
    missing = {f"{'top' if i % 2 == 0 else 'foot'} of page {i // 2 + 1}": copies.COLORS[i % len(copies.COLORS)]
               for i in range(2 * pages)}

    def look(seen) -> None:
        for part, color in list(missing.items()):
            if has_color(seen, viewer.whole, color):
                del missing[part]

    def moved(one, other) -> bool:
        return not viewers.same(one.crop(viewer.area), other.crop(viewer.area))

    look(screen)
    # The scrolling keys move whatever has the keyboard: nothing at first, or the list of small pages beside the
    # document. Tab on until Page Down, from the start, has shown everything.
    for _ in range(30):
        if not missing:
            break
        screen = scroll_on(viewer, screen, look, missing, 8 * pages)
        if missing:
            key("Tab")
            settled(limit=2, pause=0.3)
            screen = scrolled_to("Home")
            look(screen)
    problems = [f"Page Down never brought the {part} into view" for part in missing]
    if not problems and pages > 1 and not moved(scrolled_to("Home"), screen):
        problems.append("Home did not go back toward the start")
    return problems


def identify(viewer, name: str, kinds: list[str], links: int, save: pathlib.Path) -> tuple[dict[int, int], dict]:
    """Which link each stop holds, told by pressing Enter on it, and what its focus looks like."""
    hits: dict[int, int] = {}
    rings: dict[int, dict] = {}
    for stop, kind in enumerate(kinds, 1):
        if len(set(hits.values())) == links or (kind == "viewer" and hits):
            break
        if kind == "viewer":
            continue
        base, focused = tab_to(viewer, f"{name}.marked.pdf", stop)
        got = pressed_enter()
        if got:
            hits[stop] = got[0]
            focused.save(save / f"stop-{stop:02d}.png")
            rings[got[0]] = {"stop": stop, **ring_of(viewer, name, stop, base, focused, save)}
    return hits, rings


def forward(found: list[dict], hits: dict[int, int], problems: dict) -> None:
    """Every link is reached and opened, in the order of the tags."""
    first_visit = list(dict.fromkeys(hits[stop] for stop in sorted(hits)))
    for n, link in enumerate(found):
        if link["target"] is None:
            problems["2.1.1"].append(f"link {n + 1} leads nowhere that could be opened")
        elif n not in first_visit:
            problems["2.1.1"].append(f"link {n + 1} was never reached and opened with Tab and Enter")
    if first_visit != sorted(first_visit):
        problems["2.4.3"].append(f"Tab reached the links in the order {[n + 1 for n in first_visit]}")
    # The tags could be as wrong as the viewer: Tab must also read down the page
    if first_visit != sorted(first_visit, key=lambda n: found[n]["at"]):
        problems["2.4.3"].append(f"Tab went back up the page: {[n + 1 for n in first_visit]}")


def leaving(viewer, name: str, kinds: list[str], last: int, problems: dict) -> None:
    """Tab goes on to the viewer's own controls, and the address bar can be used from the last link."""
    if "viewer" not in kinds[last:]:
        problems["2.1.2"].append("Tab never went from the document back to the viewer's controls")
    if not leave_by_address(viewer, name, last):
        problems["2.1.2"].append("Ctrl+L and an address did not leave the document")


def backward(viewer, name: str, hits: dict[int, int], problems: dict) -> None:
    """Shift+Tab from the last link goes back through them, in one walk: Enter leaves the focus where it was."""
    last, back = max(hits), []
    tab_to(viewer, f"{name}.marked.pdf", last)
    for _ in range(last - min(hits)):
        key("shift+Tab")
        settled()
        back += pressed_enter()[:1]
    wanted = [hits[s] for s in sorted(hits, reverse=True) if s < last]
    if list(dict.fromkeys(back)) != list(dict.fromkeys(wanted)):
        problems["2.4.3"].append(f"Shift+Tab went {[n + 1 for n in back]}, not the reverse of Tab")


def marks(viewer, found: list[dict], rings: dict, problems: dict) -> dict:
    """Each focused link has a mark that can be seen, and none of it is out of view."""
    scales = [(r["box"][2] - r["box"][0]) / found[n]["width"] for n, r in rings.items() if r["box"] and found[n]["width"] > 1]
    scale = statistics.median(scales) if scales else 0
    area = viewer.area
    for n, ring in sorted(rings.items()):
        box, link = ring["box"], found[n]
        width, height = (box[2] - box[0], box[3] - box[1]) if box else (0, 0)
        # The web pages' rule (e2e/a11y/checks.js, keyboardWalk): a link with no size is invisible, and the mark
        # must change, clearly (3:1), at least half as many pixels as the link's outline is long.
        edge = 2 * (link["width"] + link["height"]) * scale
        if link["width"] < 2 or link["height"] < 2:
            problems["2.4.7"].append(f"link {n + 1}: focus goes to a link with no size")
        elif ring["strong"] < edge / 2:
            problems["2.4.7"].append(f"link {n + 1}: no focus mark that can be seen ({ring['strong']} clear pixels, outline {edge:.0f})")
        if not box:
            problems["2.4.11"].append(f"link {n + 1} has the focus, and nothing of it is on the screen")
            continue
        clipped = box[0] <= area[0] or box[1] <= area[1] or box[2] >= area[2] or box[3] >= area[3]
        if clipped or width < 0.9 * link["width"] * scale or height < 0.9 * link["height"] * scale:
            problems["2.4.11"].append(f"link {n + 1}: part of the focused link is out of view ({width}x{height})")
    return {"rings": rings, "scale": round(scale, 3)}


def opened(viewer, name: str, found: list[dict], hits: dict[int, int], save: pathlib.Path, problems: dict) -> dict:
    """A link inside the file brings the place it leads to into view."""
    seen = {}
    for stop, n in sorted(hits.items()):
        spot = found[n]["target"]
        if "page" not in spot:
            continue
        base = viewer.open(f"{name}.targets.pdf")
        seen[n] = {"in_view_before": has_color(base, viewer.area, copies.COLORS[n])}
        key("Tab", stop)
        settled()
        key("Return")
        time.sleep(1)
        after = settled()
        after.save(save / f"link-{n + 1:02d}-opened.png")
        if not has_color(after, viewer.area, copies.COLORS[n]):
            problems["2.1.1"].append(f"link {n + 1}: Enter did not bring page {spot['page'] + 1}, where it leads, into view")
    return seen


# A planted file is tried only for what it was planted for
PARTS = {"planted-cropped": "scroll", "planted-trap": "leave", "planted-held": "leave", "planted-untabbed": "links", "planted-dead": "links",
         "planted-order": "links", "planted-unsized": "links", "planted-offpage": "links"}


def check(viewer, path: pathlib.Path, work: pathlib.Path, out: pathlib.Path) -> dict:
    name = path.stem
    part = PARTS.get(name)
    found, other = copies.links(work / path.name)
    copies.make(work / path.name, work, found, cropped=name == "planted-cropped")
    pages = len(copies.PdfReader(work / path.name).pages)
    save = out / name
    save.mkdir(parents=True, exist_ok=True)
    problems: dict[str, list[str]] = {c: [] for c in CRITERIA}
    seen = {"links": len(found), "pages": pages, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "other": other, "problems": problems}
    problems["2.4.3"] += [f"link {n + 1} is not in the tags" for n, link in enumerate(found) if not link["tagged"]]
    if part in (None, "scroll"):
        problems["2.1.1"] += scroll_check(viewer, name, pages)
    if part == "scroll":
        return seen

    kinds = sweep(viewer, name, 30 + 2 * len(found), save)
    hits, rings = identify(viewer, name, kinds, len(found), save) if found and part != "leave" else ({}, {})
    seen |= {"stops": kinds, "hits": hits}
    # With no link to stand on, leaving is tried from the first stop inside the document
    last = max(hits) if hits else next((s for s, k in enumerate(kinds, 1) if k in ("document", "whole")), 1)
    if part in (None, "leave"):
        leaving(viewer, name, kinds, last, problems)
    if part == "leave":
        return seen
    forward(found, hits, problems)
    if not found:
        seen["viewer_stops"] = [stop for stop, kind in enumerate(kinds, 1) if kind == "document"]
    if hits:
        seen |= marks(viewer, found, rings, problems)
        if part is None:
            backward(viewer, name, hits, problems)
            seen["targets"] = opened(viewer, name, found, hits, save, problems)
    return seen


def main() -> None:
    which, samples, out = sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
    names = sys.argv[4:] or sorted(p.stem for p in samples.glob("*.pdf"))
    out.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path("/tmp/work")
    work.mkdir(exist_ok=True)
    viewers.start_screen(work)
    viewer = viewers.VIEWERS[which]()
    report = out / "results.json"
    results = json.loads(report.read_text()) if report.exists() else {}
    for name in names:
        (work / f"{name}.pdf").write_bytes((samples / f"{name}.pdf").read_bytes())
        try:
            results[name] = check(viewer, samples / f"{name}.pdf", work, out)
        except Exception as error:  # one file that breaks must not pass, and must not stop the rest
            results[name] = {"error": repr(error)}
        finally:
            viewer.close()
        report.write_text(json.dumps(results, indent=1) + "\n")
        said = results[name].get("problems", {})
        print(which, name, results[name].get("error") or {c: p for c, p in said.items() if p} or "no problems", flush=True)


if __name__ == "__main__":
    main()
