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
"""A module that is off is closed to staff as well. A new route belongs to a module or to one of the parts below."""

from tests.support.payments import sql
from tests.support.platform import operations
from tests.support.platform import outside_calls_blocked  # noqa: F401

# Always there: accounts and settings, and what serves several modules. They look at the modules themselves.
ALWAYS_ON = """
    admin ai audit auth backup branding change-password demo-login docs email-verification health integrations login mcp me modules
    my-account notifications password-reset payments pdf platform public ready reauth register residency session sla subscriptions
    system users
""".split()


def test_every_route_of_a_module_is_closed_when_it_is_off(api_app, admin_client, outside_calls_blocked):  # noqa: F811
    of_modules = [op for op in operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE")
                  if op.path.split("/")[2] not in (*ALWAYS_ON, "logout")]
    assert len(of_modules) > 300
    sql("UPDATE core_modules SET enabled = FALSE RETURNING 1")
    answers = {op.name: op.send(admin_client) for op in of_modules}
    assert {name for name, res in answers.items() if res.status_code != 404 or "is disabled" not in res.text} == set()
