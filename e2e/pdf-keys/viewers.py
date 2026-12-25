"""Real PDF viewers on a virtual X screen, driven by real key presses. Nothing is read from inside them.

What a viewer did is learned from screenshots, and from which address it then asked a local server for.
"""
from __future__ import annotations

import functools
import glob
import http.server
import os
import pathlib
import shutil
import signal
import subprocess
import tempfile
import threading
import time

from PIL import Image, ImageChops, ImageGrab

DISPLAY = ":99"
ASKED: list[str] = []  # every address asked for that is not a file


class _Server(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        if self.path.startswith("/f/"):
            super().do_GET()
            return
        ASKED.append(self.path)
        self.send_response(204)  # the viewer stays where it was
        self.end_headers()


def start_screen(files: pathlib.Path) -> None:
    """``files`` is served as /f/."""
    os.environ["DISPLAY"] = DISPLAY
    served = pathlib.Path(tempfile.mkdtemp())
    (served / "f").symlink_to(files)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 8765), functools.partial(_Server, directory=str(served)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for command in (["Xvfb", DISPLAY, "-screen", "0", "1280x1000x24"], ["openbox"]):
        subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)


def shot() -> Image.Image:
    return ImageGrab.grab(xdisplay=DISPLAY)


def same(a: Image.Image, b: Image.Image) -> bool:
    return ImageChops.difference(a, b).getbbox() is None


def settled(limit: float = 4.0, pause: float = 0.25) -> Image.Image:
    """The screen once it has stopped changing."""
    last, end = shot(), time.time() + limit
    while time.time() < end:
        time.sleep(pause)
        now = shot()
        if same(last, now):
            return now
        last = now
    return last


def key(name: str, times: int = 1) -> None:
    for _ in range(times):
        walking = name in ("Tab", "shift+Tab")
        before = shot() if walking else None
        subprocess.run(["xdotool", "key", name], check=True)
        time.sleep(0.12)
        if walking:
            # A viewer loses a key pressed while it is busy: wait to see each Tab land before the next. A press that
            # changes nothing, as in a trap, is waited for and then counted. No press is ever sent again.
            end = time.time() + 2.5
            while same(shot(), before) and time.time() < end:
                time.sleep(0.1)
            settled(limit=2, pause=0.2)


def type_text(text: str) -> None:
    subprocess.run(["xdotool", "type", "--delay", "10", text], check=True)


def enter_address(address: str) -> None:
    """The viewer's own key for the address bar, then an address."""
    key("ctrl+l")
    time.sleep(1)
    type_text(address)
    time.sleep(1)
    key("Return")


FIREFOX_PREFS = {
    "browser.shell.checkDefaultBrowser": False, "browser.aboutwelcome.enabled": False,
    "trailhead.firstrun.didSeeAboutWelcome": True, "browser.startup.homepage_override.mstone": "ignore",
    "datareporting.policy.dataSubmissionPolicyBypassNotification": True, "pdfjs.sidebarViewOnLoad": 0,
    "app.update.disabledForTesting": True, "browser.urlbar.suggest.topsites": False, "app.normandy.enabled": False, "network.captive-portal-service.enabled": False,
    "network.connectivity-service.enabled": False, "browser.safebrowsing.downloads.remote.enabled": False,
}


class Viewer:
    name = ""
    area = (0, 0, 0, 0)  # the part of the screen that shows the document: left, top, right, bottom
    whole = (0, 0, 0, 0)  # the same part down to the window's edge, for seeing the foot of a page

    away = ("ctrl+l",)  # keys that take the focus off the page, leave the view where it was, and draw nothing over it

    def __init__(self) -> None:
        self.process: subprocess.Popen | None = None
        self.profile = ""

    def command(self, url: str) -> list[str]:
        raise NotImplementedError

    def open(self, file: str) -> Image.Image:
        """A new copy of the viewer, so that nothing is remembered from the file before."""
        self.close()
        ASKED.clear()
        self.profile = tempfile.mkdtemp()
        self.prepare()
        self.process = subprocess.Popen(self.command(f"http://127.0.0.1:8765/f/{file}"), stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, start_new_session=True)
        end = time.time() + 30
        while time.time() < end:
            time.sleep(0.5)
            if self.drawn(shot()):
                return settled(limit=8, pause=0.7)
        raise RuntimeError(f"{self.name} did not show {file}")

    def drawn(self, screen: Image.Image) -> bool:
        """A page is mostly white, so the document is up when the middle has white and also ink."""
        colors = screen.crop(self.area).resize((300, 200), Image.NEAREST).getcolors(60000) or []
        white = sum(count for count, color in colors if min(color) > 250)
        return white > 0.3 * 300 * 200 and len(colors) > 3

    def prepare(self) -> None:
        pass

    def close(self) -> None:
        if self.process:
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait()
            self.process = None
            time.sleep(0.3)
            shutil.rmtree(self.profile, ignore_errors=True)


class Chromium(Viewer):
    name = "Chromium"
    away = ("ctrl+l", "Escape")  # Escape closes the list under the address bar
    area = (290, 145, 1262, 995)
    whole = (290, 145, 1262, 998)

    def command(self, url: str) -> list[str]:
        program = sorted(glob.glob("/ms-playwright/chromium-*/chrome-linux*/chrome"))[-1]
        return [program, "--no-sandbox", "--test-type", "--no-first-run", "--password-store=basic",
                f"--user-data-dir={self.profile}", "--window-position=0,0", "--window-size=1280,1000", url]


class Firefox(Viewer):
    name = "Firefox"
    area = (8, 138, 1260, 965)  # the foot holds the address of a focused link
    whole = (8, 138, 1260, 998)

    def prepare(self) -> None:
        lines = "".join(f'user_pref("{name}", {str(value).lower() if isinstance(value, bool) else repr(value).replace(chr(39), chr(34))});\n'
                        for name, value in FIREFOX_PREFS.items())
        (pathlib.Path(self.profile) / "user.js").write_text(lines)

    def command(self, url: str) -> list[str]:
        return ["/opt/firefox/firefox", "-profile", self.profile, "-no-remote", "-width", "1280", "-height", "1000", url]


VIEWERS = {"chromium": Chromium, "firefox": Firefox}
