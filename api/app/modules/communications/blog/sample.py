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


"""An example for a city that has nothing yet."""

from ....db.rows import Conn, returned_row


def add_sample(conn: Conn, username: str) -> dict[str, int]:
    """A published post that welcomes people to the site."""
    if returned_row(conn.execute("SELECT COUNT(*) FROM blog_posts"))[0]:
        return {"blog_posts": 0}
    cat = returned_row(conn.execute(
        "INSERT INTO blog_categories (slug, name, description, is_public) "
        "VALUES ('city-updates', 'City Updates', 'Official news and community announcements.', TRUE) "
        "ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name RETURNING id"
    ))
    conn.execute(
        "INSERT INTO blog_posts (category_id, slug, title, lead_in, body, author_name, is_featured, is_published, created_by) "
        "VALUES (%s, 'welcome-to-our-city-portal', 'Welcome to Our Online City Portal', "
        "'Browse meeting agendas, apply for permits, pay utility bills, and submit 311 requests online.', "
        "'Residents and businesses can now access city agendas, municipal code, public records, and permit applications 24/7.', "
        "%s, TRUE, TRUE, %s) ON CONFLICT (slug) DO NOTHING",
        (cat[0], username, username),
    )
    return {"blog_posts": 1}
