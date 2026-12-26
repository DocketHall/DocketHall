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

"""The email about a finalized agenda opens that agenda."""

from tests.support.agendas import finalize, make_agenda
from tests.support.mail import SITE, collect, to
from tests.support.website import subscribe


def test_the_link_names_the_agenda(admin_client, monkeypatch):
    sent = collect(monkeypatch)
    reader = subscribe("agendas")
    agenda = make_agenda(admin_client, "Parks")
    finalize(admin_client, agenda["id"])
    (mail,) = to(sent, reader)
    assert f"{SITE}/#agendas/{agenda['id']}" in mail["body"]
