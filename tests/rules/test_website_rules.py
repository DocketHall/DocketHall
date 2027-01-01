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

"""How the web server container is built and run: without root rights, on an unprivileged port."""

import re

from tests.support.nginx import read_nginx_config

from tests.support.paths import REPO


def _read(path):
    return (REPO / path).read_text(encoding="utf-8")


def test_the_web_container_does_not_run_as_root():
    dockerfile = _read("web/Dockerfile")
    assert re.findall(r"^FROM (\S+?):", dockerfile, re.M)[-1] == "nginxinc/nginx-unprivileged"
    assert re.findall(r"^USER (\S+)", dockerfile, re.M)[-1] == "101"
    assert "NET_BIND_SERVICE" not in _read("docker-stack.yml")


def test_the_web_server_uses_an_unprivileged_port():
    assert re.findall(r"^EXPOSE (\d+)", _read("web/Dockerfile"), re.M) == ["8080"]
    for conf in ("web/nginx.conf", "web/nginx.demo.conf"):
        assert re.findall(r"^\s*listen\s+([^;]+);", read_nginx_config(conf), re.M) == ["8080"], conf
    assert "target: 8080" in _read("docker-stack.yml")
