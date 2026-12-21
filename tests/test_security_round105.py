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

"""Regression tests for Round 105 infrastructure & nginx security hardening."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class Round105InfraAndNginxTests(unittest.TestCase):
    def test_docker_stack_network_segmentation_and_loopback_seaweedfs(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertIn("networks: [frontend]", stack)
        self.assertIn("networks: [frontend, backend]", stack)
        self.assertIn("networks: [backend]", stack)
        self.assertNotIn("networks: [civicdesk]", stack)
        self.assertNotIn("-s3.ip.bind", stack)
        self.assertNotIn("-filer.ip.bind", stack)
        self.assertNotIn("-master.ip.bind", stack)
        self.assertNotIn("-volume.ip.bind", stack)
        self.assertIn("-s3.config=/run/secrets/seaweedfs_s3_config", stack)
        self.assertIn("-filer.exposeDirectoryData=false", stack)
        self.assertIn("10.240.0.0/24", stack)
        self.assertIn('TRUSTED_PROXIES: "${TRUSTED_PROXIES:-127.0.0.1,${FRONTEND_SUBNET:-10.240.0.0/24}}"', stack)
        self.assertNotIn("172.16.0.0/12", stack)
        self.assertNotIn("10.0.0.0/8", stack)

    def test_nginx_conf_hardening(self) -> None:
        conf = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8")
        self.assertIn("server_tokens off;", conf)
        self.assertNotIn("172.16.0.0/12", conf)
        self.assertNotIn("10.0.0.0/8", conf)

        auth_idx = conf.index("location = /_auth {")
        auth_block = conf[auth_idx : auth_idx + 400]
        self.assertIn("proxy_set_header X-Real-IP         $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-For   $remote_addr;", auth_block)
        self.assertIn("proxy_set_header X-Forwarded-Proto $forwarded_proto;", auth_block)


if __name__ == "__main__":
    unittest.main()
