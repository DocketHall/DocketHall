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

"""What the web server writes down about each request."""

import logging

from app.monitoring import observability


def test_one_time_codes_in_an_address_are_not_logged():
    observability.keep_queries_out_of_access_log()
    observability.keep_queries_out_of_access_log()  # a second start adds nothing
    access, lines = logging.getLogger("uvicorn.access"), []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(record.getMessage())
    access.addHandler(handler)
    level = access.level
    access.setLevel(logging.INFO)
    try:
        # As uvicorn writes it.
        access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "GET", "/api/subscriptions/confirm?token=secret", "1.1", 200)
    finally:
        access.removeHandler(handler)
        access.setLevel(level)
    assert lines == ['1.2.3.4:5 - "GET /api/subscriptions/confirm HTTP/1.1" 200']
