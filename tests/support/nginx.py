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

"""Waiting for something another thread or session does, instead of sleeping for a guessed time."""

"""The web server's settings as nginx sees them."""

import re

from tests.support.paths import REPO

# Where each included file comes from. security_headers.conf is left as an include.
NGINX_CONFIGS = ("web/nginx.conf", "web/nginx.demo.conf")
_NGINX_INCLUDES = {
    "/etc/nginx/nginx_http_common.conf": "web/nginx_http_common.conf",
    "/etc/nginx/nginx_server_common.conf": "web/nginx_server_common.conf",
    "/etc/nginx/nginx_rate_limits.conf": "web/nginx_rate_limits.conf",
}
# Optional files only one configuration is given (included with a trailing `*`, so nginx allows none).
_NGINX_OPTIONAL_INCLUDES = {
    "web/nginx.demo.conf": {"/etc/nginx/page_extras.conf": "web/demo_page_extras.conf"},
}
_NGINX_INCLUDE_RE = re.compile(r"include (/etc/nginx/[\w./-]+?\.conf)(\*?);")


def read_nginx_config(cfg_rel: str) -> str:
    """The configuration as nginx sees it, with the shared files put where they are included."""
    optional = _NGINX_OPTIONAL_INCLUDES.get(cfg_rel, {})

    def expand(match: re.Match[str]) -> str:
        target, wildcard = match.groups()
        source = optional.get(target) if wildcard else _NGINX_INCLUDES.get(target)
        if source is None:
            return "" if wildcard else match.group(0)
        return _NGINX_INCLUDE_RE.sub(expand, (REPO / source).read_text(encoding="utf-8"))

    return _NGINX_INCLUDE_RE.sub(expand, (REPO / cfg_rel).read_text(encoding="utf-8"))
