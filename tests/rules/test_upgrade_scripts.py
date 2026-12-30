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

"""Upgrade scripts."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support.paths import REPO

ROOT = REPO

SCRIPTS = ROOT / "scripts"

HAS_GIT = shutil.which("git") is not None

DOCKER_STUB = """#!/usr/bin/env bash
S="@STATE@"
case "$*" in
  *UpdateStatus*)
    svc="${@: -1}"
    if [ -f "$S/state.$svc" ]; then cat "$S/state.$svc"; else echo completed; fi ;;
  *ContainerSpec.Image*) echo "reg/dockethall:sha-$(git -C "@INSTALL@" rev-parse HEAD)" ;;
  "service ls"*) for s in dockethall northfield; do echo "${s}_api 1/1"; echo "${s}_web 1/1"; done ;;
  "service rollback"*) echo "${@: -1}" >> "$S/rolled_back" ;;
  "ps -q"*) echo cid ;;
  "inspect"*) echo "DOCKETHALL_COMMIT=$(cat "$S/running" 2>/dev/null || git -C "@INSTALL@" rev-parse --short HEAD)" ;;
esac
"""

def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)

def write_exec(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)

@unittest.skipUnless(HAS_GIT, "Requires git")
class HostCheckoutTestCase(unittest.TestCase):
    """An "origin" repository, a clone of it, and stub host commands."""

    def setUp(self) -> None:
        # A short path: gpg-agent sockets do not fit in long ones.
        self.tmp = Path(tempfile.mkdtemp(prefix="dh", dir="/tmp"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.origin, self.install = self.tmp / "origin", self.tmp / "install"
        self.state, self.bin = self.tmp / "state", self.tmp / "bin"
        self.stacks, self.upgrade_dir = self.tmp / "stacks", self.tmp / "upgrade"
        for d in (self.origin / "scripts", self.state, self.bin, self.stacks, self.upgrade_dir, self.tmp / "gnupg"):
            d.mkdir(parents=True)
        (self.tmp / "gnupg").chmod(0o700)
        self.env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "HOME": str(self.tmp),
            "GNUPGHOME": str(self.tmp / "gnupg"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "UPGRADE_DIR": str(self.upgrade_dir),
            "INSTALL_DIR": str(self.install),
            "ENV_FILE": str(self.tmp / "upgrade.env"),
            "STACKS_DIR": str(self.stacks),
            "CRON_FILE": str(self.tmp / "cron"),
            "BACKUP_ENV": str(self.tmp / "backup.env"),
            "LOG_DIR": str(self.tmp / "log"),
            "DOCKETHALL_UPGRADE_POLL_SECONDS": "0",
            "DOCKETHALL_UPGRADE_TIMEOUT": "1",
        }
        write_exec(
            self.bin / "docker",
            DOCKER_STUB.replace("@STATE@", str(self.state)).replace("@INSTALL@", str(self.install)),
        )
        for name in ("upgrade.sh", "upgrade-path.sh", "release-tag.sh", "demo-reset.sh", "upgrade-demo.sh"):
            shutil.copy(SCRIPTS / name, self.origin / "scripts" / name)
        # The real settings loader of deploy.sh, then a record of what it would deploy.
        loader = (SCRIPTS / "deploy.sh").read_text(encoding="utf-8").split("# 1. Swarm mode", 1)[0]
        write_exec(self.origin / "scripts" / "deploy.sh", loader + f'\nenv > "{self.state}/$STACK_NAME.env"\n[ ! -f "{self.state}/deploy_exit" ] || exit "$(cat "{self.state}/deploy_exit")"\n')
        write_exec(
            self.origin / "scripts" / "backup-all.sh",
            f'#!/usr/bin/env bash\nenv > "{self.state}/backup"\ngit -C "{self.install}" rev-parse HEAD > "{self.state}/backup_commit"\n'
            f'[ ! -f "{self.state}/backup_fails" ]\n',
        )
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.org")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")
        self.commit("one")
        proc = run(["git", "clone", "-q", self.origin, self.install], env=self.env)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def git(self, *args: str) -> str:
        proc = run(["git", *args], cwd=self.origin, env=self.env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout.strip()

    def commit(self, name: str, *args: str) -> str:
        (self.origin / "version").write_text(name, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", name, *args)
        return self.git("rev-parse", "HEAD")

    def installed(self) -> str:
        return run(["git", "rev-parse", "HEAD"], cwd=self.install, env=self.env).stdout.strip()

    def upgrade(self, **env: str) -> tuple[int, dict]:
        proc = run(["bash", self.install / "scripts" / "upgrade.sh"], env={**self.env, **env})
        self.log = "".join(p.read_text(encoding="utf-8") for p in (self.tmp / "log").glob("*.log"))
        return proc.returncode, json.loads((self.upgrade_dir / "status.json").read_text(encoding="utf-8"))

    def deployed(self, stack: str) -> dict:
        text = (self.state / f"{stack}.env").read_text(encoding="utf-8")
        return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)

RELEASE_KEY = "F920545F4D322CD95D01A0E766BE10D892319828"

GITHUB_KEY = "968479A1AFF927E37D1A566BB5690EEEBB952194"

HAS_GPG = HAS_GIT and shutil.which("gpg") is not None

# Read by deploy.sh or docker-stack.yml but not a setting to carry over: secrets
# (kept as Swarm secrets) and values computed on every run.
NOT_PERSISTED = {
    "ADMIN_INITIAL_PASSWORD", "DOCKETHALL_ENV_FILE", "DOCKETHALL_UPGRADE_COMMIT", "DB_INIT_CONFIG_HASH",
    "GEMINI_API_KEY", "PLATFORM_ADMIN_TOKEN", "PLATFORM_SUPPORT_PASSWORD", "POSTGRES_PASSWORD",
    "S3_ACCESS_KEY", "S3_SECRET_KEY", "SECRETS_ENCRYPTION_KEY", "SESSION_SECRET", "SMTP_PASSWORD",
}


class UpgradeScriptsTests(HostCheckoutTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.env["DOCKETHALL_VERIFY_GIT_SIG"] = "false"

    def test_success_is_reported_for_the_running_commit(self) -> None:
        new = self.commit("two")
        Path(self.env["ENV_FILE"]).write_text("DOCKETHALL_TAG=old\n", encoding="utf-8")
        code, status = self.upgrade()
        self.assertEqual((code, status["state"]), (0, "succeeded"), self.log)
        self.assertEqual(self.installed(), new)
        self.assertIn(f"DOCKETHALL_TAG=sha-{new}", Path(self.env["ENV_FILE"]).read_text(encoding="utf-8"))

    def test_a_backup_is_made_before_anything_changes(self) -> None:
        before = self.installed()
        self.commit("two")
        Path(self.env["ENV_FILE"]).write_text("SMTP_HOST=smtp.example.org\n", encoding="utf-8")
        Path(self.env["BACKUP_ENV"]).write_text("RESTIC_REPOSITORY=/backups\n", encoding="utf-8")
        self.assertEqual(self.upgrade()[0], 0, self.log)
        settings = (self.state / "backup").read_text(encoding="utf-8")
        self.assertIn("RESTIC_REPOSITORY=/backups\n", settings)
        self.assertNotIn("SMTP_HOST", settings)
        self.assertEqual((self.state / "backup_commit").read_text(encoding="utf-8").strip(), before)

    def test_a_failed_backup_stops_the_upgrade_unless_turned_off(self) -> None:
        before = self.installed()
        new = self.commit("two")
        Path(self.env["BACKUP_ENV"]).write_text("", encoding="utf-8")
        (self.state / "backup_fails").touch()
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertIn("backup", status["message"])
        self.assertEqual(self.installed(), before)
        self.assertFalse((self.state / "dockethall.env").exists())
        self.assertEqual(self.upgrade(DOCKETHALL_BACKUP_BEFORE_UPGRADE="false")[0], 0, self.log)
        self.assertEqual(self.installed(), new)

    def test_stored_data_in_the_way_is_named_as_the_reason(self) -> None:
        self.commit("two")
        (self.state / "deploy_exit").write_text("3", encoding="utf-8")
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertIn("cannot use the stored data", status["message"])

    def test_refusals_leave_a_failed_status(self) -> None:
        (self.install / "local-change").write_text("x", encoding="utf-8")
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertEqual(status["state"], "failed")
        self.assertIn("dirty", status["message"])

    def test_rejected_request_file_leaves_a_failed_status(self) -> None:
        (self.upgrade_dir / "request.json").symlink_to(self.tmp / "elsewhere")
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertEqual(status["state"], "failed")

    def test_nothing_the_container_leaves_can_stop_the_updater(self) -> None:
        request = self.upgrade_dir / "request.json"
        os.mkfifo(request)
        self.assertEqual(self.upgrade()[0], 0, self.log)
        self.assertFalse(request.exists())
        for name in ("request.json", "status.json"):
            (self.upgrade_dir / name).unlink(missing_ok=True)
            (self.upgrade_dir / name / "inside").mkdir(parents=True)
        self.commit("two")
        code, status = self.upgrade()
        self.assertEqual((code, status["state"]), (0, "succeeded"), self.log)
        self.assertFalse(request.exists())

    def test_nothing_restarts_when_every_city_runs_the_newest_version(self) -> None:
        new = self.commit("two")
        Path(self.env["ENV_FILE"]).write_text("DOCKETHALL_TAG=old\n", encoding="utf-8")
        city = self.stacks / "northfield.env"
        city.write_text("DOCKETHALL_TAG=old\n", encoding="utf-8")
        self.assertEqual(self.upgrade()[0], 0, self.log)
        for name in ("dockethall", "northfield"):
            (self.state / f"{name}.env").unlink()
        code, status = self.upgrade()
        self.assertEqual((code, status["state"], new.startswith(status["commit"])), (0, "succeeded", True), self.log)
        self.assertFalse(list(self.state.glob("*.env")))
        # A city that was left behind still gets its turn.
        city.write_text("DOCKETHALL_TAG=old\n", encoding="utf-8")
        self.assertEqual(self.upgrade()[0], 0, self.log)
        self.assertTrue((self.state / "northfield.env").exists())

    def test_writing_the_status_never_changes_another_file(self) -> None:
        # The container that owns the folder swaps the new file for a link as soon as it appears.
        target = self.tmp / "private"
        target.write_text("{}", encoding="utf-8")
        target.chmod(0o600)
        (self.tmp / "py").mkdir()
        (self.tmp / "py" / "sitecustomize.py").write_text(
            "import os, tempfile\nmake = tempfile.mkstemp\n"
            "def swap(*args, **kw):\n    fd, path = make(*args, **kw)\n    os.unlink(path)\n"
            f"    os.symlink({str(target)!r}, path)\n    return fd, path\n"
            "tempfile.mkstemp = swap\n",
            encoding="utf-8",
        )
        self.upgrade(PYTHONPATH=str(self.tmp / "py"))
        self.assertTrue((self.upgrade_dir / "status.json").is_symlink())
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_unsigned_upgrades_leave_a_warning_in_the_log(self) -> None:
        self.assertEqual(self.upgrade()[0], 0, self.log)
        self.assertIn("without checking who signed it", self.log)

    def test_rollback_is_not_reported_as_success(self) -> None:
        self.commit("two")
        env_file = Path(self.env["ENV_FILE"])
        env_file.write_text("DOCKETHALL_TAG=old\n", encoding="utf-8")
        for state in ("rollback_started", "rollback_completed", "paused", "updating"):
            (self.state / "state.dockethall_api").write_text(state, encoding="utf-8")
            code, status = self.upgrade()
            self.assertNotEqual(code, 0, state)
            self.assertEqual(status["state"], "failed", state)
        self.assertEqual(env_file.read_text(encoding="utf-8"), "DOCKETHALL_TAG=old\n")

    def test_another_running_commit_is_not_reported_as_success(self) -> None:
        self.commit("two")
        (self.state / "running").write_text("deadbeef", encoding="utf-8")
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertEqual(status["state"], "failed")

    def test_secondary_city_keeps_its_own_settings(self) -> None:
        self.commit("two")
        Path(self.env["ENV_FILE"]).write_text(
            "DOCKETHALL_PORT=9000\nAPP_BASE_URL=https://primary.example.org\nSTORAGE_BACKEND=local\nS3_REPLICAS=0\n"
            "SMTP_HOST=smtp.primary.example.org\nMULTI_TENANT=true\nDOCKETHALL_UPGRADE_SOURCE=/primary\n"
            "DOCKETHALL_REGISTRY=registry.example.org/\n",
            encoding="utf-8",
        )
        (self.stacks / "northfield.env").write_text(
            "DOCKETHALL_PORT=8081\nAPP_BASE_URL=https://northfield.example.org\n", encoding="utf-8"
        )
        code, _ = self.upgrade()
        self.assertEqual(code, 0, self.log)
        self.assertEqual(self.deployed("dockethall")["DOCKETHALL_PORT"], "9000")
        city = self.deployed("northfield")
        self.assertEqual(city["DOCKETHALL_PORT"], "8081")
        self.assertEqual(city["APP_BASE_URL"], "https://northfield.example.org")
        for name in ("STORAGE_BACKEND", "SMTP_HOST", "MULTI_TENANT", "DOCKETHALL_UPGRADE_SOURCE"):
            self.assertNotIn(name, city)
        self.assertEqual(city["S3_REPLICAS"], "1")
        # Where images come from belongs to the host, not to a city.
        self.assertEqual(city["DOCKETHALL_REGISTRY"], "registry.example.org/")

    def test_failed_city_is_named_and_others_still_upgrade(self) -> None:
        self.commit("two")
        for slug in ("birch", "northfield"):
            (self.stacks / f"{slug}.env").write_text("DOCKETHALL_PORT=8081\n", encoding="utf-8")
        (self.state / "state.birch_api").write_text("rollback_completed", encoding="utf-8")
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertEqual(status["state"], "failed")
        self.assertIn("birch", status["message"])
        self.assertNotIn("northfield", status["message"])
        self.assertIn("DOCKETHALL_TAG=", (self.stacks / "northfield.env").read_text(encoding="utf-8"))
        # Docker put its api back by itself. The rest of that city must not stay on the new version.
        self.assertEqual((self.state / "rolled_back").read_text(encoding="utf-8").split(), ["birch_web", "birch_worker"])

    def test_older_nightly_job_is_extended_to_every_city(self) -> None:
        cron = Path(self.env["CRON_FILE"])
        cron.write_text("15 2 * * * root /opt/dockethall/scripts/backup-offsite.sh\n", encoding="utf-8")
        self.assertEqual(self.upgrade()[0], 0, self.log)
        self.assertEqual(cron.read_text(encoding="utf-8"), "15 2 * * * root /opt/dockethall/scripts/backup-all.sh\n")


@unittest.skipUnless(HAS_GPG, "Requires git and gpg")
class SignedReleasesTestCase(HostCheckoutTestCase):
    """The same, with a release key and a server that still trusts only GitHub's."""

    def setUp(self) -> None:
        super().setUp()
        self.addCleanup(run, ["gpgconf", "--kill", "gpg-agent"], env=dict(self.env))
        self.release_key, self.github_key = self.new_key("release"), self.new_key("github")
        self.git("config", "user.signingkey", self.release_key)

        lib = self.origin / "scripts" / "release-tag.sh"
        text = lib.read_text(encoding="utf-8")
        text = text.replace(RELEASE_KEY, self.release_key).replace(GITHUB_KEY, self.github_key)
        lib.write_text(text, encoding="utf-8")
        (self.origin / "scripts" / "release-signing-key.asc").write_text(self.export(self.release_key), encoding="utf-8")
        self.commit("keys")
        run(["git", "pull", "-q"], cwd=self.install, env=self.env)

        # A server set up by an earlier version: only GitHub's key in its keyring.
        self.keyring = self.tmp / "server-gnupg"
        self.keyring.mkdir(mode=0o700)
        self.env["RELEASE_GNUPGHOME"] = str(self.keyring)
        self.server_gpg("--import", input=self.export(self.github_key))

    def new_key(self, name: str) -> str:
        proc = run(
            ["gpg", "--batch", "--pinentry-mode", "loopback", "--passphrase", "", "--status-fd", "1",
             "--quick-generate-key", f"{name} <{name}@example.org>", "ed25519", "sign", "never"],
            env=self.env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return re.search(r"KEY_CREATED \w ([0-9A-F]{40})", proc.stdout)[1]

    def export(self, key: str) -> str:
        return run(["gpg", "--batch", "--armor", "--export", key], env=self.env).stdout

    def server_gpg(self, *args: str, **kw) -> str:
        proc = run(["gpg", "--batch", *args], env={**self.env, "GNUPGHOME": str(self.keyring)}, **kw)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def server_keys(self) -> set[str]:
        return set(re.findall(r"^fpr:+([0-9A-F]{40}):", self.server_gpg("--list-keys", "--with-colons"), re.M))


class UpgradeScripts2Tests(SignedReleasesTestCase):
    def test_old_keyring_is_migrated(self) -> None:
        self.assertEqual(self.server_keys(), {self.github_key})
        tip = self.commit("two", "-S")
        self.assertEqual(self.upgrade()[0], 0, self.log)
        self.assertEqual(self.installed(), tip)
        self.assertEqual(self.server_keys(), {self.release_key})

    def test_code_signed_by_another_known_key_is_refused(self) -> None:
        before = self.installed()
        self.commit("two", f"-S{self.github_key}")
        self.git("tag", "-u", self.github_key, "-m", "1.1.0", "v1.1.0")
        # Even a key that is still in the server's keyring is not the release key.
        other = self.new_key("other")
        self.server_gpg("--import", input=self.export(other))
        self.git("tag", "-u", other, "-m", "1.2.0", "v1.2.0")
        for script in ("upgrade.sh", "upgrade-demo.sh"):
            proc = run(["bash", self.install / "scripts" / script], env=self.env)
            self.assertNotEqual(proc.returncode, 0, script)
            self.assertEqual(self.installed(), before, script)
        self.assertIn(other, self.server_keys())

    def test_key_from_the_incoming_version_is_not_trusted(self) -> None:
        before = self.installed()
        (self.origin / "scripts" / "release-signing-key.asc").write_text(self.export(self.github_key), encoding="utf-8")
        lib = self.origin / "scripts" / "release-tag.sh"
        lib.write_text(lib.read_text(encoding="utf-8").replace(self.release_key, self.github_key), encoding="utf-8")
        self.commit("two", f"-S{self.github_key}")
        self.assertNotEqual(self.upgrade()[0], 0)
        self.assertEqual(self.installed(), before)
        self.assertEqual(self.server_keys(), {self.release_key})

    def test_demo_upgrade_uses_the_signed_release(self) -> None:
        release = self.commit("two")
        self.git("tag", "-s", "v1.1.0", "-m", "1.1.0")
        self.commit("three")
        proc = run(["bash", self.install / "scripts" / "upgrade-demo.sh"], env=self.env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.installed(), release)

    def test_unsigned_main_upgrades_to_newest_signed_release(self) -> None:
        self.commit("two")
        self.git("tag", "-s", "v1.9.0", "-m", "1.9.0")
        release = self.commit("three")
        self.git("tag", "-s", "v1.10.0", "-m", "1.10.0")
        self.commit("four")
        self.git("tag", "-a", "v1.11.0", "-m", "not signed")
        code, status = self.upgrade()
        self.assertEqual((code, status["state"]), (0, "succeeded"), self.log)
        self.assertEqual(self.installed(), release)

    def test_signed_main_is_preferred(self) -> None:
        self.git("tag", "-s", "v1.0.0", "-m", "1.0.0")
        tip = self.commit("two", "-S")
        self.assertEqual(self.upgrade()[0], 0, self.log)
        self.assertEqual(self.installed(), tip)

    def test_unsigned_code_is_refused(self) -> None:
        before = self.installed()
        self.commit("two")
        self.git("tag", "v1.1.0")
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertEqual(status["state"], "failed")
        self.assertEqual(self.installed(), before)
        self.assertFalse((self.state / "dockethall.env").exists())

    def test_never_moves_back_to_an_older_release(self) -> None:
        self.git("tag", "-s", "v1.0.0", "-m", "1.0.0")
        # An old signed tag published again under a newer name.
        self.git("update-ref", "refs/tags/v9.0.0", self.git("rev-parse", "refs/tags/v1.0.0"))
        newer = self.commit("two")
        run(["git", "pull", "-q"], cwd=self.install, env=self.env)
        self.commit("three")
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertEqual(status["state"], "failed")
        self.assertEqual(self.installed(), newer)

    def test_shallow_install_finds_the_release(self) -> None:
        shutil.rmtree(self.install)
        run(["git", "clone", "-q", "--depth", "1", f"file://{self.origin}", self.install], env=self.env)
        release = self.commit("two")
        self.git("tag", "-s", "v1.1.0", "-m", "1.1.0")
        self.commit("three")
        self.assertEqual(self.upgrade()[0], 0, self.log)
        self.assertEqual(self.installed(), release)

    def test_demo_reset_continues_on_installed_code_when_unverified(self) -> None:
        before = self.installed()
        self.commit("two")
        snap = self.tmp / "snap"
        snap.mkdir()
        (snap / "demo_seed.sql").write_text("", encoding="utf-8")
        (snap / "demo_files.tar.gz").write_text("", encoding="utf-8")
        write_exec(self.bin / "docker", f'#!/usr/bin/env bash\necho "$*" >> "{self.state}/calls"\n')
        write_exec(self.bin / "curl", "#!/bin/sh\nexit 0\n")
        proc = run(["bash", self.install / "scripts" / "demo-reset.sh"], env={**self.env, "SNAP_DIR": str(snap)})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Demo reset complete", proc.stdout)
        self.assertEqual(self.installed(), before)
        self.assertIn("DROP SCHEMA public", (self.state / "calls").read_text(encoding="utf-8"))


@unittest.skipUnless(HAS_GPG, "Requires git and gpg")
class ReleasesOnTheWayTests(SignedReleasesTestCase):
    """A server older than the newest version accepts installs the releases between them in turn."""

    def setUp(self) -> None:
        super().setUp()
        # Notes each deployment: the stack and the commit.
        deploy = self.origin / "scripts" / "deploy.sh"
        note = f'echo "$STACK_NAME $(git rev-parse HEAD)" >> "{self.state}/deployed"\n'
        write_exec(deploy, deploy.read_text(encoding="utf-8").replace("\nenv > ", f"\n{note}env > ", 1))
        backup = self.origin / "scripts" / "backup-all.sh"
        write_exec(backup, backup.read_text(encoding="utf-8") + f'echo made >> "{self.state}/backups"\n')
        Path(self.env["BACKUP_ENV"]).write_text("", encoding="utf-8")
        self.releases = {"v1.0.0": self.release("v1.0.0")}
        run(["git", "pull", "-q", "--tags"], cwd=self.install, env=self.env)
        Path(self.env["ENV_FILE"]).write_text(f"DOCKETHALL_TAG=sha-{self.installed()}\n", encoding="utf-8")

    def release(self, version: str, oldest: str | None = None, sign: str = "-s") -> str:
        (self.origin / "scripts" / "supported-releases.json").write_text(json.dumps({"oldest_direct": oldest}), encoding="utf-8")
        commit = self.commit(version)
        self.git("tag", sign, version, "-m", version)
        return commit

    def deployments(self) -> list[tuple[str, str]]:
        """(stack, version) in the order in which they were deployed."""
        path = self.state / "deployed"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        names = {self.git("rev-parse", f"{tag}^{{commit}}"): tag for tag in self.git("tag").split()}
        return [(stack, names.get(commit, commit)) for stack, commit in (line.split() for line in lines)]

    def test_each_release_is_installed_in_turn_after_one_backup(self) -> None:
        self.release("v1.1.0")
        self.release("v1.2.0")
        self.release("v2.0.0", oldest="v1.1.0")
        self.release("v2.1.0", oldest="v1.1.0")
        newest = self.release("v3.0.0", oldest="v2.0.0")
        (self.stacks / "northfield.env").write_text("DOCKETHALL_PORT=8081\n", encoding="utf-8")
        code, status = self.upgrade()
        self.assertEqual((code, status["state"]), (0, "succeeded"), self.log)
        self.assertEqual(self.installed(), newest)
        self.assertEqual(self.deployments(), [
            (stack, version) for version in ("v1.2.0", "v2.1.0", "v3.0.0") for stack in ("dockethall", "northfield")
        ])
        self.assertEqual((self.state / "backups").read_text(encoding="utf-8"), "made\n")
        for part in ("Starting DocketHall upgrade", "installing v1.2.0 first", "installing v2.1.0 first"):
            self.assertIn(part, self.log)

    def test_no_stop_is_made_where_none_is_needed(self) -> None:
        self.release("v1.1.0")
        newest = self.release("v2.0.0", oldest="v1.0.0")
        self.assertEqual(self.upgrade()[0], 0, self.log)
        self.assertEqual(self.installed(), newest)
        self.assertEqual(self.deployments(), [("dockethall", "v2.0.0")])

    def test_the_rest_runs_with_the_updater_that_was_installed(self) -> None:
        script = self.origin / "scripts" / "upgrade.sh"
        write_exec(script, script.read_text(encoding="utf-8").replace('cd "$INSTALL_DIR"\n', 'cd "$INSTALL_DIR"\necho "newer updater"\n', 1))
        self.release("v1.1.0")
        self.release("v2.0.0", oldest="v1.1.0")
        self.assertEqual(self.upgrade()[0], 0, self.log)
        self.assertEqual(self.log.count("newer updater"), 1)

    def test_an_unsigned_release_is_never_a_stop(self) -> None:
        before = self.installed()
        self.release("v1.1.0", sign="-a")
        self.release("v2.0.0", oldest="v1.1.0")
        for checked in ("true", "false"):
            code, status = self.upgrade(DOCKETHALL_VERIFY_GIT_SIG=checked)
            self.assertNotEqual(code, 0)
            self.assertEqual(status["state"], "failed")
            self.assertIn("no signed release leads from here", status["message"])
            self.assertEqual(self.installed(), before)
        self.assertEqual(self.deployments(), [])
        self.assertFalse((self.state / "backups").exists())

    def test_a_limit_that_cannot_be_read_stops_the_upgrade(self) -> None:
        before = self.installed()
        for text in ("{", '{"oldest_direct": "--all"}', '{"oldest_direct": "v1.5.0"}'):
            (self.origin / "scripts" / "supported-releases.json").write_text(text, encoding="utf-8")
            self.commit(text, "-S")
            code, status = self.upgrade()
            self.assertNotEqual(code, 0, text)
            self.assertEqual((status["state"], self.installed()), ("failed", before), text)

    def test_a_failed_step_ends_the_upgrade_and_the_next_try_goes_on(self) -> None:
        self.release("v1.1.0")
        newest = self.release("v2.0.0", oldest="v1.1.0")
        before = self.installed()
        for slug in ("birch", "northfield"):
            (self.stacks / f"{slug}.env").write_text(f"DOCKETHALL_TAG=sha-{before}\n", encoding="utf-8")
        (self.state / "state.birch_api").write_text("rollback_completed", encoding="utf-8")
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertIn("birch", status["message"])
        self.assertEqual({version for _, version in self.deployments()}, {"v1.1.0"})
        # The checkout is at v1.1.0 now, but this city still has the older tables.
        (self.state / "state.birch_api").unlink()
        (self.state / "deployed").unlink()
        code, status = self.upgrade()
        self.assertEqual((code, status["state"]), (0, "succeeded"), self.log)
        self.assertEqual(self.installed(), newest)
        self.assertEqual([v for stack, v in self.deployments() if stack == "birch"], ["v1.1.0", "v2.0.0"])

    def test_a_failure_after_a_stop_says_what_is_installed(self) -> None:
        self.release("v1.1.0")
        deploy = self.origin / "scripts" / "deploy.sh"
        write_exec(deploy, deploy.read_text(encoding="utf-8") + "\nexit 3\n")
        self.release("v2.0.0", oldest="v1.1.0")
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertEqual(status["state"], "failed")
        self.assertIn("v1.1.0 was installed first", status["message"])
        self.assertIn("cannot use the stored data", status["message"])

    def test_a_stack_that_never_records_its_version_does_not_repeat_a_step(self) -> None:
        self.release("v1.1.0")
        self.release("v2.0.0", oldest="v1.1.0")
        script = self.origin / "scripts" / "upgrade.sh"
        text = script.read_text(encoding="utf-8").replace('update_persisted_tag "$ENV_FILE" "sha-${FULL_COMMIT}"\n', "")
        write_exec(self.install / "scripts" / "upgrade.sh", text)
        run(["git", "update-index", "--assume-unchanged", "scripts/upgrade.sh"], cwd=self.install, env=self.env)
        code, status = self.upgrade()
        self.assertNotEqual(code, 0)
        self.assertIn("is not recorded as running it", status["message"])
        self.assertEqual(self.deployments(), [("dockethall", "v1.1.0")])

    def test_the_demo_goes_one_step_at_a_time(self) -> None:
        stop = self.release("v1.1.0")
        newest = self.release("v2.0.0", oldest="v1.1.0")
        for commit, says in ((stop, "run this script once more"), (newest, "Demo containers")):
            proc = run(["bash", self.install / "scripts" / "upgrade-demo.sh"], env=self.env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(self.installed(), commit)
            self.assertIn(says, proc.stdout)

    def test_the_installer_does_not_skip_a_stop(self) -> None:
        installer = (SCRIPTS / "install-vps.sh").read_text(encoding="utf-8")
        step = "sync_repository() {" + installer.split("sync_repository() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        script = f"set -euo pipefail\nselect_install_ref() {{ git fetch -q --tags origin && echo refs/tags/$WANTED; }}\n{step}sync_repository\n"
        before = self.installed()
        stop = self.release("v1.1.0")
        self.release("v2.0.0", oldest="v1.1.0")
        for wanted, installed in (("v2.0.0", before), ("v1.1.0", stop)):
            proc = run(["bash", "-c", script], env={**self.env, "WANTED": wanted})
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(self.installed(), installed)
            self.assertEqual("keeping the installed version" in proc.stderr, wanted == "v2.0.0")


@unittest.skipUnless(HAS_GIT, "Requires git")
class DemoUpgradeTests(HostCheckoutTestCase):
    def upgrade_demo(self, check: int) -> tuple[subprocess.CompletedProcess, list[str]]:
        calls = self.state / "calls"
        calls.unlink(missing_ok=True)
        write_exec(self.bin / "docker", f'#!/usr/bin/env bash\necho "$*" >> "{calls}"\ncase "$*" in *upgrade_check*) exit {check} ;; esac\n')
        proc = run(["bash", self.install / "scripts" / "upgrade-demo.sh"], env={**self.env, "DOCKETHALL_VERIFY_GIT_SIG": "false"})
        return proc, [line.split("docker-compose.demo.yml ", 1)[1] for line in calls.read_text(encoding="utf-8").splitlines()]

    def test_the_new_version_is_asked_before_the_old_one_stops(self) -> None:
        proc, calls = self.upgrade_demo(check=0)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([call.split()[0] for call in calls], ["build", "run", "up", "ps"])
        self.assertIn("--no-deps", calls[1])

    def test_a_database_it_cannot_use_leaves_the_demo_running(self) -> None:
        proc, calls = self.upgrade_demo(check=3)
        self.assertEqual(proc.returncode, 3)
        self.assertIn("cannot use this database", proc.stderr)
        self.assertEqual([call.split()[0] for call in calls], ["build", "run"])

    def test_a_check_that_cannot_run_does_not_stop_it(self) -> None:
        proc, calls = self.upgrade_demo(check=1)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("could not be checked", proc.stderr)
        self.assertIn("up -d api web", calls)


CHECK_DOCKER_STUB = """#!/usr/bin/env bash
case "$1" in
  ps) echo "$RUNNING" ;;
  inspect) printf 'POSTGRES_HOST=db\\nPOSTGRES_PASSWORD_FILE=/run/secrets/pw\\nMULTI_TENANT=true\\nSMTP_HOST=mail\\n' ;;
  exec) echo hunter2 ;;
  run) echo "$POSTGRES_PASSWORD $*" > "$CALLS"; exit "$CHECK_EXIT" ;;
esac
"""


class StoredDataCheckTests(unittest.TestCase):
    def check(self, running: str = "cid", result: int = 0) -> tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            write_exec(Path(tmp) / "docker", CHECK_DOCKER_STUB)
            calls = Path(tmp) / "calls"
            proc = run(
                ["bash", SCRIPTS / "check-stored-data.sh", "new-image"],
                env={"PATH": f"{tmp}:{os.environ['PATH']}", "RUNNING": running, "CHECK_EXIT": str(result), "CALLS": str(calls)},
            )
            return proc.returncode, proc.stderr, calls.read_text(encoding="utf-8") if calls.exists() else ""

    def test_the_new_image_reads_the_running_database(self) -> None:
        code, _, called = self.check()
        self.assertEqual(code, 0)
        self.assertTrue(called.startswith("hunter2 run "), called)
        self.assertNotIn("hunter2", called.removeprefix("hunter2"), "The password must not be on the command line")
        for part in ("container:cid", "POSTGRES_HOST=db", "MULTI_TENANT=true", "new-image python3 -m app.upgrade_check"):
            self.assertIn(part, called)
        self.assertNotIn("SMTP_HOST", called)

    def test_only_records_to_correct_stop_the_deploy(self) -> None:
        code, message, _ = self.check(result=3)
        self.assertEqual(code, 3)
        self.assertIn("Nothing was deployed", message)
        code, message, _ = self.check(result=125)
        self.assertEqual(code, 0)
        self.assertIn("could not be checked", message)

    def test_a_first_install_has_nothing_to_check(self) -> None:
        self.assertEqual(self.check(running="")[::2], (0, ""))


class UpgradeScripts3Tests(unittest.TestCase):
    def test_every_setting_deploy_reads_is_saved(self) -> None:
        deploy = (SCRIPTS / "deploy.sh").read_text(encoding="utf-8")
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        loader = deploy.split("for _k in ", 1)[1].split("; do", 1)[0]
        used = set(re.findall(r"\$\{([A-Z][A-Z0-9_]+)(?=[:}+-])", stack))
        used |= set(loader.replace("\\", " ").split())
        used -= NOT_PERSISTED
        self.assertIn("DOCKETHALL_PORT", used)

        installer = (SCRIPTS / "install-vps.sh").read_text(encoding="utf-8")
        block = installer.split("write_env_file /etc/dockethall/upgrade.env", 1)[1].split("==> Deploying", 1)[0]
        # The provisioner's own list ends where the file is handed to deploy.sh.
        provision = (SCRIPTS / "provision-city.sh").read_text(encoding="utf-8")
        saved = provision.split("for _kv_name in ", 1)[1].split("; do", 1)[0]
        for name in sorted(used):
            self.assertRegex(block, rf"\b{name}\b", "install-vps.sh must save it")
            self.assertRegex(saved, rf"\b{name}\b", "provision-city.sh must save it")
            self.assertRegex(loader, rf"\b{name}\b", "deploy.sh must let the caller override it")

    def test_unsaved_port_is_taken_from_the_running_stack(self) -> None:
        loader = (SCRIPTS / "deploy.sh").read_text(encoding="utf-8").split("# 1. Swarm mode", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            write_exec(Path(tmp) / "docker", '#!/bin/sh\n[ "$5" = "dockethall_web" ] && echo "9443 "\n')
            for extra, want in (({}, "9443"), ({"DOCKETHALL_PORT": "8500"}, "8500"), ({"STACK_NAME": "new"}, "8080")):
                proc = run(
                    ["bash", "-c", loader + '\nprintf "%s" "$DOCKETHALL_PORT"'],
                    env={"PATH": f"{tmp}:{os.environ['PATH']}", "DOCKETHALL_ENV_FILE": "/nonexistent", **extra},
                )
                self.assertEqual((proc.returncode, proc.stdout), (0, want), proc.stderr)

    def test_every_stack_is_backed_up_even_if_one_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "stacks").mkdir()
            shutil.copy(SCRIPTS / "backup-all.sh", base / "backup-all.sh")
            write_exec(
                base / "backup-offsite.sh",
                "#!/usr/bin/env bash\n"
                f'echo "$STACK_NAME|${{DOCKETHALL_SECRET_PREFIX-}}|$BACKUP_DIR|$BACKUP_RCLONE_REMOTE" >> "{base}/calls"\n'
                '[ "$STACK_NAME" != "dockethall" ]\n',
            )
            (base / "stacks" / "birch.env").write_text("DOCKETHALL_PORT=8081\n", encoding="utf-8")
            (base / "stacks" / "northfield.env").write_text("DOCKETHALL_SECRET_PREFIX=nf_\n", encoding="utf-8")
            proc = run(
                ["bash", base / "backup-all.sh"],
                env={
                    "PATH": os.environ["PATH"], "STACKS_DIR": str(base / "stacks"),
                    "BACKUP_DIR": "/backups/city", "BACKUP_RCLONE_REMOTE": "remote:bucket",
                },
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("dockethall", proc.stderr)
            self.assertEqual(
                (base / "calls").read_text(encoding="utf-8").splitlines(),
                [
                    "dockethall||/backups/city|remote:bucket",
                    "birch|birch_|/backups/city-birch|remote:bucket/birch",
                    "northfield|nf_|/backups/city-northfield|remote:bucket/northfield",
                ],
            )

    def test_installer_schedules_every_stack(self) -> None:
        installer = (SCRIPTS / "install-vps.sh").read_text(encoding="utf-8")
        cron = installer.split("cat >/etc/cron.d/dockethall", 1)[1].split("\nEOF", 1)[0]
        self.assertIn("scripts/backup-all.sh", cron)


class UpgradeScripts4Tests(unittest.TestCase):
    def rerun(self, saved: str, show: str = "", **caller: str) -> list[str]:
        installer = (SCRIPTS / "install-vps.sh").read_text(encoding="utf-8")
        block = installer.split("# Re-running the installer", 1)[1].split('\nDOMAIN="${DOMAIN:-}"', 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "upgrade.env").write_text(saved, encoding="utf-8")
            script = "set -euo pipefail\n#" + block.replace("/etc/dockethall", tmp) + (
                '\nprintf "%s|" "${DOMAIN:-}" "${COOKIE_SECURE:-}" "${SMTP_HOST:-}" "${DOCKETHALL_TAG:-}" "${DOCKETHALL_PORT:-}"'
            ) + show
            proc = run(["bash", "-c", script], env={"PATH": os.environ["PATH"], **caller})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.warnings = proc.stderr
        return proc.stdout.split("|")[:-1]

    SAVED = "DOMAIN=a.example.org\nCOOKIE_SECURE=true\nSMTP_HOST=smtp.example.org\nDOCKETHALL_TAG=sha-old\nDOCKETHALL_PORT=9000\n"

    def test_saved_settings_survive_and_the_caller_wins(self) -> None:
        self.assertEqual(self.rerun(self.SAVED), ["a.example.org", "true", "smtp.example.org", "", "9000"])
        self.assertEqual(
            self.rerun(self.SAVED, DOCKETHALL_PORT="9100", DOCKETHALL_TAG="v2"),
            ["a.example.org", "true", "smtp.example.org", "v2", "9100"],
        )

    def test_skipping_the_signature_check_lasts_for_one_run(self) -> None:
        def check(saved: str, **caller: str) -> tuple[str, str]:
            show = '\nprintf "%s|%s|" "${DOCKETHALL_VERIFY_GIT_SIG:-true}" "$PERSISTED_VERIFY_GIT_SIG"'
            this_run, later = self.rerun(saved, show, **caller)[-2:]
            return this_run, later

        off = "DOCKETHALL_VERIFY_GIT_SIG=false\n"
        self.assertEqual(check(""), ("true", "true"))
        self.assertEqual(self.warnings, "")
        self.assertEqual(check("", DOCKETHALL_VERIFY_GIT_SIG="false"), ("false", "true"))
        self.assertIn("this run only", self.warnings)
        # A server that already saved the setting keeps it, with a warning, until told otherwise.
        self.assertEqual(check(off), ("false", "false"))
        self.assertIn("every upgrade installs unsigned code", self.warnings)
        self.assertEqual(check(off, DOCKETHALL_VERIFY_GIT_SIG="true"), ("true", "true"))

        installer = (SCRIPTS / "install-vps.sh").read_text(encoding="utf-8")
        self.assertIn('DOCKETHALL_VERIFY_GIT_SIG "$PERSISTED_VERIFY_GIT_SIG"', installer)

    def test_the_updater_marker_replaces_a_link_without_following_it(self) -> None:
        installer = (SCRIPTS / "install-vps.sh").read_text(encoding="utf-8")
        step = installer.split('chmod 700 "$UPGRADE_DIR"\n', 1)[1].split("export DOCKETHALL_UPGRADE_SOURCE", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / ".host-watcher-enabled"
            marker.symlink_to(Path(tmp) / "elsewhere")
            proc = run(["bash", "-c", "set -euo pipefail\n" + step], env={"PATH": os.environ["PATH"], "UPGRADE_DIR": tmp})
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(marker.is_file() and not marker.is_symlink())
            self.assertFalse((Path(tmp) / "elsewhere").exists())

    def test_adding_a_domain_does_not_keep_the_plain_http_cookie_setting(self) -> None:
        self.assertEqual(
            self.rerun("DOMAIN=''\nCOOKIE_SECURE=false\n", DOMAIN="b.example.org")[:2], ["b.example.org", ""]
        )


class UpgradeScripts5Tests(unittest.TestCase):
    def ports(self, sshd: str = "", ss: str = "", connection: str = "") -> list[str]:
        installer = (SCRIPTS / "install-vps.sh").read_text(encoding="utf-8")
        func = "ssh_ports() {" + installer.split("ssh_ports() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        with tempfile.TemporaryDirectory() as tmp:
            write_exec(Path(tmp) / "sshd", f"#!/bin/sh\nprintf '%s' '{sshd}'\n")
            write_exec(Path(tmp) / "ss", f"#!/bin/sh\nprintf '%s' '{ss}'\n")
            env = {"PATH": f"{tmp}:{os.environ['PATH']}"}
            if connection:
                env["SSH_CONNECTION"] = connection
            proc = run(["bash", "-c", f"set -euo pipefail\n{func}ssh_ports"], env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout.split()

    def test_custom_ports_stay_open(self) -> None:
        self.assertEqual(self.ports(sshd="port 2222\nport 2200\npermitrootlogin no\n"), ["2222", "2200"])
        self.assertEqual(self.ports(connection="198.51.100.7 50000 203.0.113.5 2022"), ["2022"])
        self.assertEqual(self.ports(ss='LISTEN 0 128 [::]:2222 [::]:* users:(("sshd",pid=1,fd=4))\n'), ["2222"])

    def test_falls_back_to_the_default_port(self) -> None:
        self.assertEqual(self.ports(), ["22"])
