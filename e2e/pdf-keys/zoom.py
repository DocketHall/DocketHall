"""Zoom a PDF to 200% and 400% in one viewer, scroll over a page with the mouse wheel, and say what could not be seen.

usage (inside the container, see zoom.sh): zoom.py <viewer> <pages> <out>
<pages> is what e2e/a11y/tools/pdf_zoom_pages.py wrote. Each screenshot is laid on the page as another program drew it. Every
word must be whole in at least one screenshot, look like the page, and be as sharp. Planted: a page cut off, words
covered, a blurred page, and a reader who cannot scroll sideways.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

import viewers

LIKE = 0.75  # how much a word on the screen must look like the word on the page: 1 is the same
SHARP = 0.5  # of the sharpness of the page drawn at that size. A page drawn for 100% has under 0.15 at 200%
SURE = 0.2  # how much a whole view must look like its place on the page: an empty view gets 0.1, a blurred one 0.3, a good one 0.6
SHRINK = 2


def edges(picture: np.ndarray) -> np.ndarray:
    across, down = np.zeros_like(picture), np.zeros_like(picture)
    across[:, 1:] = np.diff(picture, axis=1)
    down[1:] = np.diff(picture, axis=0)
    return np.abs(across) + np.abs(down)


def small(picture: np.ndarray) -> np.ndarray:
    rows, columns = (side // SHRINK * SHRINK for side in picture.shape)
    return picture[:rows, :columns].reshape(rows // SHRINK, SHRINK, columns // SHRINK, SHRINK).mean(axis=(1, 3))


class Page:
    def __init__(self, folder: pathlib.Path, name: str, zoom: int):
        self.image = np.asarray(Image.open(folder / f"{name}-{zoom}.png").convert("L"), dtype=np.float32)
        scale = zoom / 100 * 96 / 72
        self.words = [([round(v * scale) for v in word[:4]], word[4]) for word in json.loads((folder / f"{name}.json").read_text())]
        self.seen = [0.0] * len(self.words)  # how like the page each word looked, at best
        self.sharp = [0.0] * len(self.words)
        self.edges = small(edges(self.image))

    def place(self, shot: np.ndarray, near: tuple[int, int, int, int]) -> tuple[int, int] | None:
        """Where on the page the top left corner of the screenshot is, as (x, y). It may be above or left of the page.

        Nothing if no place looks like it, as when the view is empty.

        ``near`` is the least and most x, and the least and most y, that the last scroll can have led to.
        """
        view = small(edges(shot))
        size = [a + b for a, b in zip(self.edges.shape, view.shape, strict=True)]
        match = np.fft.irfft2(np.fft.rfft2(self.edges, size) * np.conj(np.fft.rfft2(view, size)), size)
        # Measured against how much there is at each place. Otherwise a busy part of the page wins over the right one
        there = np.fft.irfft2(np.fft.rfft2(self.edges ** 2, size) * np.conj(np.fft.rfft2(np.ones_like(view), size)), size)
        match = match / np.sqrt(np.maximum(there, there.max() * 0.01))
        xs = np.arange(near[0] // SHRINK, near[1] // SHRINK + 1)
        ys = np.arange(near[2] // SHRINK, near[3] // SHRINK + 1)
        part = match[np.ix_(ys % size[0], xs % size[1])]
        best = (-1.0, 0, 0)
        fine_page, fine_shot = edges(self.image), edges(shot)
        # The rows of a table look much alike from afar, so look closely at the best few places
        for _ in range(6):
            row, column = np.unravel_index(int(part.argmax()), part.shape)
            x, y = int(xs[column]) * SHRINK, int(ys[row]) * SHRINK
            for down in range(y - 2, y + 3):
                for right in range(x - 2, x + 3):
                    one, other = overlap(fine_page, fine_shot, right, down)
                    if one.size > shot.size // 4:
                        best = max(best, (likeness(one, other), right, down))
            part[max(0, row - 4):row + 5, max(0, column - 4):column + 5] = -np.inf
        return (best[1], best[2]) if best[0] >= SURE else None

    def look(self, shot: np.ndarray, near: tuple[int, int, int, int]) -> tuple[int, int] | None:
        at = self.place(shot, near)
        if at is None:
            return None
        left, top = at
        rows, columns = shot.shape
        for number, ((x0, y0, x1, y1), _) in enumerate(self.words):
            if x0 - left < 0 or y0 - top < 0 or x1 - left > columns or y1 - top > rows:
                continue
            page, screen = self.image[y0:y1, x0:x1], shot[y0 - top:y1 - top, x0 - left:x1 - left]
            if min(page.shape) < 3:
                continue
            like = likeness(page, screen)
            if like > self.seen[number]:
                self.seen[number] = like
                self.sharp[number] = float(edges(edges(screen)).std() / max(1e-6, edges(edges(page)).std()))
        return at


def overlap(page: np.ndarray, shot: np.ndarray, left: int, top: int) -> tuple[np.ndarray, np.ndarray]:
    x0, y0 = max(0, left), max(0, top)
    x1, y1 = min(page.shape[1], left + shot.shape[1]), min(page.shape[0], top + shot.shape[0])
    if x1 <= x0 or y1 <= y0:
        return page[:0], shot[:0]
    return page[y0:y1, x0:x1], shot[y0 - top:y1 - top, x0 - left:x1 - left]


def likeness(one: np.ndarray, other: np.ndarray) -> float:
    a, b = one - one.mean(), other - other.mean()
    return float((a * b).sum() / max(1e-6, float(np.sqrt((a * a).sum() * (b * b).sum()))))


WHEEL = {"up": 4, "down": 5, "left": 6, "right": 7}


def wheel(way: str, times: int) -> None:
    subprocess.run(["xdotool", "click", "--repeat", str(times), "--delay", "40", str(WHEEL[way])], check=True)


class Window:
    """The part of the page that the viewer shows, moved with the wheel and laid on the page after each move."""

    def __init__(self, area, page: Page, save: pathlib.Path):
        self.area, self.page, self.save = area, page, save
        self.width, self.height = area[2] - area[0], area[3] - area[1]
        self.views = 0
        self.clicks = {"right": 4, "down": 4}
        self.step: dict[str, float] = {}  # how far one click goes, in pixels. Viewers differ
        self.screen = self.shot()
        save.mkdir(parents=True, exist_ok=True)
        subprocess.run(["xdotool", "mousemove", str((area[0] + area[2]) // 2), str((area[1] + area[3]) // 2)], check=True)
        self.far_left()
        self.left, self.top = self.look((-self.width // 2, self.width // 2, -self.height // 2, self.height // 2)) or (0, 0)
        self.start = self.left

    def shot(self) -> Image.Image:
        """The whole screen: two empty parts of a page differ only in the viewer's scrollbars."""
        return viewers.settled(limit=5, pause=0.3).convert("RGB")

    def far_left(self) -> None:
        before = None
        while before is None or self.screen.tobytes() != before.tobytes():
            before = self.screen
            wheel("left", 80)
            self.screen = self.shot()

    def look(self, near: tuple[int, int, int, int]) -> tuple[int, int] | None:
        self.views += 1
        view = self.screen.crop(self.area)
        view.save(self.save / f"view-{self.views:03d}.png")
        return self.page.look(np.asarray(view.convert("L"), dtype=np.float32), near)

    def move(self, way: str) -> bool:
        """One step right or down. False if nothing moved, so this is the end."""
        wheel(way, self.clicks[way])
        before, self.screen = self.screen, self.shot()
        if self.screen.tobytes() == before.tobytes():
            return False
        old, side = (self.left, self.width) if way == "right" else (self.top, self.height)
        if way == "right":
            at = self.look((old - 40, old + side, self.top - 8, self.top + 8))
        else:
            self.left = self.start
            at = self.look((self.start - 8, self.start + 8, old - 40, old + side))
        if at is None:  # an empty part of the page: go by the wheel
            moved = round(self.clicks[way] * self.step.get(way, 0))
            at = (old + moved, self.top) if way == "right" else (self.left, old + moved)
        elif way not in self.step and (moved := (at[0] if way == "right" else at[1]) - old) > 0:
            # Learn this from the first move: a later one may stop at the page's edge
            self.step[way] = moved / self.clicks[way]
            self.clicks[way] = max(1, min(30, int(0.45 * side / self.step[way])))
        self.left, self.top = at
        return True


def walk(viewer, file: str, number: int, page: Page, zoom: int, save: pathlib.Path, sideways: bool) -> int:
    """From the top left of the page, along each line of views and then down, until nothing moves. Returns the views."""
    viewer.open(f"{file}#page={number}&zoom={zoom}")
    window = Window(viewer.area, page, save)
    rows, columns = page.image.shape
    for _ in range(60):
        while sideways and window.left + window.width < columns and window.move("right"):
            pass
        if window.top + window.height >= rows:
            break
        if sideways:
            window.far_left()
        if not window.move("down"):
            break
    return window.views


def result(page: Page, views: int, save: pathlib.Path) -> dict:
    unseen = [word for (_, word), like in zip(page.words, page.seen, strict=True) if like < LIKE]
    blurred = [word for (_, word), like, sharp in zip(page.words, page.seen, page.sharp, strict=True) if like >= LIKE and sharp < SHARP]
    picture = Image.fromarray(page.image.astype(np.uint8)).convert("RGB")
    draw = ImageDraw.Draw(picture)
    for (box, _), like, sharp in zip(page.words, page.seen, page.sharp, strict=True):
        draw.rectangle(box, outline="red" if like < LIKE else "orange" if sharp < SHARP else "green", width=2)
    picture.save(save / "words-seen.png")
    return {"words": len(page.words), "views": views, "not_seen_whole": unseen, "blurred": blurred,
            "least_like": round(min(page.seen), 2), "least_sharp": round(min(page.sharp), 2), "pass": not unseen and not blurred}


def main() -> None:
    viewer = viewers.VIEWERS[sys.argv[1]]()
    pages, out = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]) / sys.argv[1]
    viewers.start_screen(pages)
    found = {}
    work = [(path.stem, True) for path in sorted(pages.glob("*.json"))]
    # A reader who cannot scroll sideways: the good page that the planted ones are made from
    work.append((next(name for name, _ in work if not name.startswith("planted")), False))
    for name, sideways in work:
        file, number = name.rsplit("-p", 1)
        for zoom in (200, 400):
            label = f"{name if sideways else 'planted-no-sideways-p1'} {zoom}%"
            page = Page(pages, name, zoom)
            save = out / label.replace(" ", "-").rstrip("%")
            found[label] = result(page, walk(viewer, f"{file}.pdf", int(number), page, zoom, save, sideways), save)
            row = found[label]
            print(label, "PASS" if row["pass"] else "FAIL", {k: v if not isinstance(v, list) else len(v) for k, v in row.items()}, flush=True)
            (out / "results.json").write_text(json.dumps(found, indent=1))
    viewer.close()
    missed = [label for label, row in found.items() if label.startswith("planted") and row["pass"]]
    failed = [label for label, row in found.items() if not label.startswith("planted") and not row["pass"]]
    print(f"planted faults not caught: {missed or 'none'}; pages with a fault: {failed or 'none'}")
    raise SystemExit(1 if missed or failed else 0)


if __name__ == "__main__":
    main()
