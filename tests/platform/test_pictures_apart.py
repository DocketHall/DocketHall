# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Uploaded pictures are opened by a separate process, never by the web server: a small file can unpack to a huge picture."""

import io
import subprocess
import threading

from fastapi import HTTPException
from PIL import Image
import pytest

from app.processes import picture_process
from app.storage import images
from app.processes.child_process import TooMuchOutput


def webp(size=(8, 8)) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", size).save(out, "WEBP")
    return out.getvalue()


def test_the_web_server_never_decodes_the_picture(monkeypatch):
    raw = webp()

    def fail(*_args, **_kwargs):
        raise AssertionError("decoded in the web server")

    monkeypatch.setattr(Image, "open", fail)
    assert picture_process.picture_opens(raw)
    assert images.clean_picture(raw)[2].startswith(b"RIFF")


def test_a_picture_that_needs_too_much_memory_is_refused(monkeypatch):
    raw = webp((3000, 3000))
    monkeypatch.setattr(picture_process, "_MEMORY_BYTES", 80 * 1024 * 1024)
    with pytest.raises(ValueError, match="Invalid or unsupported"):
        picture_process.picture_without_details(raw, "webp")


def test_one_picture_is_opened_at_a_time_and_the_turn_is_given_back(monkeypatch):
    monkeypatch.setattr(picture_process, "_TURNS", threading.BoundedSemaphore(1))
    monkeypatch.setattr(picture_process, "_SECONDS", 0)
    answers = iter([subprocess.CompletedProcess([], 1, b"", b"broken"), subprocess.CompletedProcess([], 0, b"", b"")])
    seen = []

    def run(*_args, **_kwargs):
        with pytest.raises(HTTPException) as busy:
            picture_process.picture_opens(b"another")
        seen.append(busy.value.status_code)
        return next(answers)

    monkeypatch.setattr(picture_process, "run_limited", run)
    assert [picture_process.picture_opens(b"one"), picture_process.picture_opens(b"two")] == [False, True]
    assert seen == [503, 503]


@pytest.mark.parametrize("stopped", [subprocess.TimeoutExpired("worker", 30), TooMuchOutput()])
def test_a_picture_that_takes_too_long_or_grows_too_much_is_refused(monkeypatch, stopped):
    def stop(*_args, **_kwargs):
        raise stopped

    monkeypatch.setattr(picture_process, "run_limited", stop)
    with pytest.raises(ValueError, match="Invalid or unsupported"):
        images.strip_image_metadata(webp(), "webp", strict=True)
    assert images.strip_image_metadata(b"as it was", "webp") == b"as it was"


def test_the_worker_is_given_no_passwords(monkeypatch):
    given = []
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    monkeypatch.setattr(picture_process, "run_limited", lambda *_, env, **__: given.append(env) or subprocess.CompletedProcess([], 0, b"", b""))
    assert picture_process.picture_opens(b"x")
    assert "POSTGRES_PASSWORD" not in given[0]
