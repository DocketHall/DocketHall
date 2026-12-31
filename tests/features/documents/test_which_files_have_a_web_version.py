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

"""Which files of a list have a web version that residents can open."""
from tests.support.payments import sql


def web_version(kind, number, status="approved"):
    sql("INSERT INTO accessible_html_companions (source_type, source_id, title, html_content, status) VALUES (%s, %s, 'Bid', '<p>Bid</p>', %s)",
        kind, number, status)


def test_only_approved_versions_of_the_files_asked_for_count(api_app):
    from app.db import pool
    from app.pdf_accessibility.companions import approved_web_versions, with_web_version

    web_version("agenda_document", 1)
    web_version("agenda_document", 2, "draft")
    web_version("notice", 3)
    web_version("agenda_document", 4)
    web_version("agenda_document", 5)
    sql("INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exemption_type, exempt_reason) "
        "VALUES ('agenda_document', 4, 'archived_exempt', 'archived_web', 'Historic reference')")
    with pool.connection() as conn:
        asked = [1, 2, 3, 4]
        assert with_web_version(conn, "agenda_document", asked) == {1} == set(approved_web_versions(conn, "agenda_document", asked))
        assert with_web_version(conn, "agenda_document", []) == set()
