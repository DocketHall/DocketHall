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

"""The server scripts do not report success for work they did not do. Docker and the firewall are stubs."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.support.paths import REPO

SCRIPTS = REPO / "scripts"


def stub(folder: Path, name: str, body: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
    (folder / name).chmod(0o755)


def run(folder: Path, command: list, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(c) for c in command], capture_output=True, text=True,
        env={"PATH": f"{folder}:{os.environ['PATH']}", **env},
    )


def back_up(tmp_path: Path, settings: str, running: str, **env: str) -> subprocess.CompletedProcess:
    stub(tmp_path / "bin", "docker", f"""
case "$1 $2" in
  "ps -q") for s in {running}; do case "$*" in *"_$s") echo "$s-container" ;; esac; done ;;
  "service inspect") printf '{settings}' ;;
  "exec db-container") echo dump ;;
  "cp "*) mkdir -p "$3"; echo "$2" > "$3/copied-from" ;;
esac""")
    return run(tmp_path / "bin", ["bash", SCRIPTS / "backup-offsite.sh"], BACKUP_DIR=str(tmp_path / "backups"), **env)


def saved(tmp_path: Path) -> list[Path]:
    return list((tmp_path / "backups").glob("*/storage_data.tar.gz"))


def stored_in(archive: Path) -> str:
    return subprocess.run(["tar", "-xzOf", str(archive), "./copied-from"], capture_output=True, text=True).stdout.strip()


SEAWEEDFS = r"STORAGE_BACKEND=s3\nS3_ENDPOINT=seaweedfs:8333\n"
LOCAL = r"STORAGE_BACKEND=local\nS3_ENDPOINT=seaweedfs:8333\n"
EXTERNAL = r"STORAGE_BACKEND=s3\nS3_ENDPOINT=https://s3.example.org\n"


@pytest.mark.parametrize(("settings", "running", "source"), [
    (SEAWEEDFS, "db api seaweedfs", "seaweedfs-container:/data"),
    (SEAWEEDFS, "db seaweedfs", "seaweedfs-container:/data"),
    (LOCAL, "db api seaweedfs", "api-container:/data/records"),
])
def test_the_backup_copies_the_documents_from_where_they_are(tmp_path, settings, running, source):
    proc = back_up(tmp_path, settings, running)
    assert proc.returncode == 0, proc.stderr
    assert [stored_in(a) for a in saved(tmp_path)] == [source]


@pytest.mark.parametrize(("settings", "running"), [
    (SEAWEEDFS, "db api"),
    (LOCAL, "db seaweedfs"),
    (EXTERNAL, "db api seaweedfs"),
])
def test_the_backup_fails_when_it_cannot_include_the_documents(tmp_path, settings, running):
    proc = back_up(tmp_path, settings, running)
    assert proc.returncode != 0
    assert "No backup was made" in proc.stderr
    assert "Snapshot saved" not in proc.stdout
    assert saved(tmp_path) == []


def test_an_external_provider_can_be_left_to_back_up_its_own_documents(tmp_path):
    proc = back_up(tmp_path, EXTERNAL, "db api", BACKUP_DOCUMENTS_ELSEWHERE="true")
    assert proc.returncode == 0, proc.stderr
    assert "the documents are NOT in it" in proc.stdout


def test_an_encrypted_backup_leaves_nothing_readable_behind(tmp_path):
    stub(tmp_path / "bin", "gpg", 'while [ "$1" != "-o" ]; do shift; done; cat > /dev/null; echo secret > "$2"')
    proc = back_up(tmp_path, SEAWEEDFS, "db api seaweedfs", BACKUP_GPG_PASSPHRASE="correct horse")
    assert proc.returncode == 0, proc.stderr
    [folder] = (path for path in (tmp_path / "backups").iterdir() if path.is_dir())
    assert [path.name for path in folder.iterdir()] == ["backup.tar.gpg"]


def test_only_the_owner_can_read_a_backup(tmp_path):
    assert back_up(tmp_path, SEAWEEDFS, "db api seaweedfs").returncode == 0
    open_to_others = [path for path in (tmp_path / "backups").rglob("*") if path.stat().st_mode & 0o077]
    assert open_to_others == []


@pytest.mark.parametrize(("setting", "value"), [
    ("DOMAIN", "a.example.org; rm -rf /"), ("DOMAIN", "-a.example.org"), ("DOCKETHALL_PORT", "80"), ("DOCKETHALL_PORT", "8080 "), ("INSTALL_DIR", "/opt/$(id)"),
])
def test_the_installer_refuses_a_setting_that_could_do_harm(tmp_path, setting, value):
    stub(tmp_path / "bin", "id", "echo 0")
    for name in ("apt-get", "curl", "docker", "git", "systemctl"):
        stub(tmp_path / "bin", name, f'echo {name} >> "{tmp_path}/did"')
    proc = run(tmp_path / "bin", ["bash", SCRIPTS / "install-vps.sh"], **{setting: value})
    assert proc.returncode != 0
    assert "ERROR" in proc.stderr
    assert not (tmp_path / "did").exists()


def purge(tmp_path: Path, rm: str = "exit 0", nodes: str = "one", prefix: str = "") -> subprocess.CompletedProcess:
    stub(tmp_path / "bin", "docker", f"""
echo "$*" >> "{tmp_path}/calls"
case "$1 $2" in
  "node ls") printf '%s\\n' {nodes} ;;
  "config ls") echo dockethall_db_init_abc ;;
  "volume rm"|"secret rm"|"config rm") {rm} ;;
esac""")
    stub(tmp_path / "bin", "sleep", "exit 0")
    (tmp_path / "stack.env").write_text(prefix, encoding="utf-8")
    return run(
        tmp_path / "bin", ["bash", SCRIPTS / "teardown.sh", "--purge", "--yes"],
        DOCKETHALL_ENV_FILE=str(tmp_path / "stack.env"),
    )


@pytest.mark.parametrize("rm", [
    "exit 0",
    'echo "Error response from daemon: get $3: no such volume" >&2; exit 1',
    'echo "Error response from daemon: secret $3 not found" >&2; exit 1',
])
def test_a_purge_that_leaves_nothing_behind_succeeds(tmp_path, rm):
    proc = purge(tmp_path, rm)
    assert proc.returncode == 0, proc.stderr
    assert "Purged volumes, secrets and configs." in proc.stdout


def test_a_purge_lists_what_remains_and_tries_everything_else(tmp_path):
    proc = purge(tmp_path, 'case "$3" in dockethall_pgdata|session_secret) echo "volume is in use" >&2; exit 1 ;; esac')
    assert proc.returncode != 0
    assert "volume dockethall_pgdata" in proc.stderr
    assert "secret session_secret" in proc.stderr
    assert "Purged" not in proc.stdout
    assert "config rm dockethall_db_init_abc" in (tmp_path / "calls").read_text(encoding="utf-8")


def test_a_purge_cannot_vouch_for_other_nodes(tmp_path):
    proc = purge(tmp_path, nodes="one two")
    assert proc.returncode != 0
    assert "other nodes" in proc.stderr


def test_a_purge_uses_the_secret_prefix_the_city_saved(tmp_path):
    assert purge(tmp_path, prefix="DOCKETHALL_SECRET_PREFIX=nf_\n").returncode == 0
    assert "secret rm nf_postgres_password" in (tmp_path / "calls").read_text(encoding="utf-8")


def install_firewall(tmp_path: Path, **stubs: str) -> subprocess.CompletedProcess:
    """The installer's firewall steps and its closing report, writing into a temporary folder."""
    installer = (SCRIPTS / "install-vps.sh").read_text(encoding="utf-8")
    ssh_ports = "ssh_ports() {" + installer.split("ssh_ports() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
    steps = installer.split("# >>> firewall", 1)[1].split("# <<< firewall", 1)[0]
    summary = installer.split("# >>> summary", 1)[1]
    script = "set -euo pipefail\nDOCKETHALL_PORT=9000\nDOMAIN=a.example.org\n" + ssh_ports + "#" + steps + "#" + summary
    script = script.replace("/usr/local/sbin", str(tmp_path)).replace("/etc/systemd/system", str(tmp_path))
    for name in ("ufw", "iptables", "ip6tables", "systemctl", "sshd", "ss"):
        stub(tmp_path / "bin", name, stubs.get(name, "exit 0"))
    return run(tmp_path / "bin", ["bash", "-c", script])


def test_an_install_with_a_working_firewall_succeeds(tmp_path):
    proc = install_firewall(tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "installation complete" in proc.stdout


@pytest.mark.parametrize(("name", "body", "told"), [
    ("ufw", 'case "$*" in *enable*) exit 1 ;; esac', "'ufw --force enable' failed"),
    ("iptables", 'case "$1" in -C|-I) exit 1 ;; esac', "NOT blocked from outside: 9000"),
    ("iptables", 'case "$1" in -L) exit 1 ;; esac', "NOT blocked from outside: 9000"),
    ("systemctl", '[ "$1" != "enable" ]', "open after a reboot"),
])
def test_an_install_with_a_failed_firewall_says_so(tmp_path, name, body, told):
    proc = install_firewall(tmp_path, **{name: body})
    assert proc.returncode != 0
    assert told in proc.stderr
    assert "installation complete" not in proc.stdout


def test_the_firewall_is_not_enabled_if_ssh_could_not_be_allowed(tmp_path):
    proc = install_firewall(tmp_path, ufw=f'echo "$*" >> "{tmp_path}/ufw"; [ "$*" != "allow 22/tcp" ]')
    assert proc.returncode != 0
    assert "enable" not in (tmp_path / "ufw").read_text(encoding="utf-8")


@pytest.mark.parametrize("firewall_exit", [0, 1])
def test_provisioning_a_city_reports_a_failed_firewall(tmp_path, firewall_exit):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "etc").mkdir()
    (tmp_path / "cron").write_text("", encoding="utf-8")
    text = (SCRIPTS / "provision-city.sh").read_text(encoding="utf-8")
    for real, fake in (("/usr/local/sbin", "sbin"), ("/etc/dockethall", "etc"), ("/etc/cron.d/dockethall", "cron")):
        text = text.replace(real, str(tmp_path / fake))
    (tmp_path / "scripts" / "provision-city.sh").write_text(text, encoding="utf-8")
    stub(tmp_path / "scripts", "deploy.sh", f'touch "{tmp_path}/deployed"')
    stub(tmp_path / "sbin", "dockethall-firewall.sh", f"exit {firewall_exit}")
    stub(tmp_path / "bin", "docker", "exit 0")
    stub(tmp_path / "bin", "sed", "exit 0")
    proc = run(tmp_path / "bin", ["bash", tmp_path / "scripts" / "provision-city.sh"], STACK_NAME="birch", DOCKETHALL_PORT="8081")
    assert (tmp_path / "deployed").exists()
    assert proc.returncode == firewall_exit, proc.stderr
    assert ("Port 8081" in proc.stderr) == bool(firewall_exit)
