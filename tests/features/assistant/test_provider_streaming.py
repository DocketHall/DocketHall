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

"""How many answers are sent at once, and how long one waits for a reader who has stopped."""

import itertools
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from app.ai_assistant import streaming


def test_no_more_places_are_taken_than_there_are():
    places = streaming.Places(2, a_city=3)
    taken = [places.take() for _ in range(3)]
    assert [bool(place) for place in taken] == [True, True, False]


def test_no_more_than_256_events_wait_for_the_reader():
    events = streaming._Events()
    sender = threading.Thread(target=lambda: [events.send("delta", {}) for _ in range(300)], daemon=True)
    sender.start()
    sender.join(timeout=2)
    try:
        assert sender.is_alive()
        assert events.waiting.qsize() == 256
    finally:
        events.reader_left.set()
        sender.join(timeout=5)


def test_a_reader_who_takes_nothing_for_a_minute_is_given_up(monkeypatch):
    monkeypatch.setattr(streaming, "MAX_WAITING_EVENTS", 0)
    clock = itertools.count(0, 61)
    monkeypatch.setattr(streaming, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    events = streaming._Events()
    with ThreadPoolExecutor(1) as threads:
        sending = threads.submit(events.send, "delta", {})
        try:
            with pytest.raises(TimeoutError, match="consumer stalled"):
                sending.result(timeout=5)
            assert events.reader_left.is_set()
        finally:
            events.reader_left.set()
