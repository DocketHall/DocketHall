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

"""Upgrades."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.setup import updates

from tests.support.paths import REPO

ROOT = REPO


class UpgradesTests(unittest.TestCase):
    def test_fetch_github_commits_sanitizes_network_errors(self):
        from unittest import mock

        from app.setup import updates

        with mock.patch("urllib.request.urlopen", side_effect=OSError("internal-proxy-secret.local:3128 refused")):
            commits, err = updates._fetch_github_commits("example/repo")
        self.assertEqual(commits, [])
        self.assertEqual(err, "Unable to reach GitHub API")
        self.assertNotIn("internal-proxy-secret", err)

    def test_trigger_system_upgrade_creates_status_json_with_0640_mode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(updates, "UPGRADE_DIR", tmpdir),
                patch.object(updates, "require_not_demo_mode"),
                patch.object(updates, "_read_upgrade_state", return_value=(True, {})),
                patch.object(updates, "record_event"),
            ):
                res = updates.trigger_system_upgrade(user={"username": "admin1"}, _reauth={})
            self.assertTrue(res["queued"])
            st_mode = stat.S_IMODE(os.stat(os.path.join(tmpdir, "status.json")).st_mode)
            self.assertEqual(st_mode & 0o007, 0)

    def test_updates_repo_validation_and_nofollow_status_read(self):
        from app.setup import updates

        for bad_repo in ("", "noslash", "a/b/c", "a/..", "../b", "a/b?x=1", "a/b#frag"):
            commits, err = updates._fetch_github_commits(bad_repo)
            self.assertEqual(commits, [])
            self.assertEqual(err, "Invalid GitHub repository configured")

        with tempfile.TemporaryDirectory() as tmpdir:
            secret_file = Path(tmpdir) / "secret.json"
            secret_file.write_text(json.dumps({"state": "leaked"}), encoding="utf-8")
            upgrade_dir = Path(tmpdir) / "upgrade"
            upgrade_dir.mkdir()
            (upgrade_dir / ".host-watcher-enabled").touch()
            (upgrade_dir / "upgrade.log").write_text("should not be read", encoding="utf-8")
            os.symlink(secret_file, upgrade_dir / "status.json")

            with patch.object(updates, "UPGRADE_DIR", str(upgrade_dir)):
                supported, status_data = updates._read_upgrade_state()
                self.assertTrue(supported)
                self.assertEqual(status_data, {"state": "idle"})
                with patch.object(updates, "_cached_github_commits", return_value=([], "")):
                    answer = updates.get_system_updates(_={})
                self.assertNotIn("upgrade_log", answer)
                self.assertNotIn("should not be read", json.dumps(answer))

    def test_upgrades_use_verified_releases_and_keep_the_callers_settings(self) -> None:
        key_file = ROOT / "scripts" / "release-signing-key.asc"
        self.assertTrue(key_file.is_file())
        self.assertIn("-----BEGIN PGP PUBLIC KEY BLOCK-----", key_file.read_text(encoding="utf-8"))

        upgrade = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        self.assertNotIn("FETCH_HEAD", upgrade)
        self.assertIn('REMOTE_REF="$(verified_release_ref "$UPGRADE_BRANCH" HEAD)"', upgrade)
        self.assertIn('git merge --ff-only "$REMOTE_REF"', upgrade)
        self.assertIn("update_persisted_tag", upgrade)

        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertIn('if [ -n "${DOCKETHALL_UPGRADE_COMMIT:-}" ]; then', deploy)
        self.assertNotIn('[ -n "${DOCKETHALL_UPGRADE_COMMIT:-}" ] && [ "$DOCKETHALL_TAG" = "latest" ]', deploy)
        self.assertIn("/etc/dockethall/${DOCKETHALL_SECRET_PREFIX}initial-admin-password", deploy)

        # Functional bash test: load_stack_env_defaults preserves caller vars & DOCKETHALL_UPGRADE_COMMIT overrides pinned tag
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / "upgrade.env"
            env_path.write_text(
                "APP_BASE_URL=https://primary.example.gov\n"
                "DOCKETHALL_TAG=sha-1111111111111111111111111111111111111111\n"
                "STORAGE_BACKEND=s3\n",
                encoding="utf-8",
            )
            harness = (
                "set -euo pipefail\n"
                + deploy.split("# 1. Swarm mode", 1)[0]
                + '\nprintf "%s|%s|%s\\n" "${APP_BASE_URL:-}" "${DOCKETHALL_TAG:-}" "${STORAGE_BACKEND:-}"\n'
            )
            new_sha = "2222222222222222222222222222222222222222"
            proc = subprocess.run(
                ["bash", "-c", harness],
                cwd=str(ROOT),
                env={
                    "PATH": os.environ.get("PATH", ""),
                    "DOCKETHALL_ENV_FILE": str(env_path),
                    "DOCKETHALL_UPGRADE_COMMIT": new_sha,
                    "APP_BASE_URL": "https://override.example.gov",
                },
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.strip(),
                f"https://override.example.gov|sha-{new_sha}|s3",
            )
