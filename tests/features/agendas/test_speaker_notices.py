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


"""Staff are told when residents sign up to speak, but not once for every resident."""

import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.payments import ok


@pytest.fixture()
def clock(monkeypatch):
    """The time in seconds, with no notice sent so far."""
    from app.agendas import speakers_and_board

    now = SimpleNamespace(seconds=100_000.0)
    monkeypatch.setattr(speakers_and_board, "time", SimpleNamespace(monotonic=lambda: now.seconds))
    monkeypatch.setattr(speakers_and_board, "_SPEAKER_NOTIFY_LAST", {})
    return now


def test_one_notice_per_agenda_in_five_minutes(admin_client, anon_client, clock, monkeypatch):
    from app.agendas import speakers_and_board

    told = []
    monkeypatch.setattr(speakers_and_board, "send_notification_email", lambda event, subject, *a, **kw: told.append(subject.split(": ")[1]))
    first, second = (finalize(admin_client, make_agenda(admin_client)["id"])["id"] for _ in range(2))

    def sign_up(agenda, name):
        ok(anon_client.post(f"/api/agendas/public/{agenda}/speakers", json={"speaker_name": name}), 201)

    sign_up(first, "Ann")
    sign_up(first, "Bo")
    sign_up(second, "Cy")
    clock.seconds += 299
    sign_up(first, "Di")
    clock.seconds += 2
    sign_up(first, "Ed")
    assert told == ["Ann", "Cy", "Ed"]


def test_two_sign_ups_at_once_give_one_notice(clock, monkeypatch):
    from app.agendas import speakers_and_board

    both = threading.Barrier(2)

    class Notices(dict):
        def get(self, *args):
            found = super().get(*args)
            try:
                both.wait(timeout=1)  # Without a lock, both requests get here before either writes.
            except threading.BrokenBarrierError:
                pass
            return found

    monkeypatch.setattr(speakers_and_board, "_SPEAKER_NOTIFY_LAST", Notices())
    with ThreadPoolExecutor(2) as threads:
        sent = list(threads.map(speakers_and_board._should_send_speaker_notification, [1, 1]))
    assert sorted(sent) == [False, True]
