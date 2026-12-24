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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
from types import SimpleNamespace


def test_the_first_notice_is_sent_even_right_after_the_server_started(monkeypatch):
    from app.modules.agendas import live_meeting as speakers

    uptime = [10.0]
    monkeypatch.setattr(speakers, "time", SimpleNamespace(monotonic=lambda: uptime[0]))
    monkeypatch.setattr(speakers, "_SPEAKER_NOTIFY_LAST", {})
    assert speakers._should_send_speaker_notification(1) is True
    assert speakers._should_send_speaker_notification(1) is False
    uptime[0] += speakers._SPEAKER_NOTIFY_COOLDOWN_SECONDS
    assert speakers._should_send_speaker_notification(1) is True
