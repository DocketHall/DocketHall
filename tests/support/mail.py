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

"""The mail a request leads to, collected as a mail server would receive it."""

from tests.support.website import outgoing_mail

SITE = "https://city.example.com"


def collect(monkeypatch) -> list[dict]:
    """Outgoing mail switched on, with links to SITE."""
    from app.env import settings

    monkeypatch.setattr(settings, "app_base_url", SITE)
    return outgoing_mail(monkeypatch)


def to(sent: list[dict], address: str) -> list[dict]:
    return [message for message in sent if address in message["to"]]
