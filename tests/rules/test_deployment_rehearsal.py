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

"""What a rehearsal on real servers found: rolling back, restoring, and noticing that the site is down."""

import hashlib
import os
import re
import subprocess
import tarfile
from pathlib import Path

import pytest

from tests.support.paths import REPO

SCRIPTS = REPO / "scripts"


def stub(folder: Path, name: str, body: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
    (folder / name).chmod(0o755)


def run(folder: Path, command: list, cwd: Path | None = None, typed: str = "", **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(c) for c in command], capture_output=True, text=True, cwd=cwd, input=typed,
        env={"PATH": f"{folder}:{os.environ['PATH']}", **env},
    )


def calls(tmp_path: Path) -> str:
    file = tmp_path / "calls"
    return file.read_text(encoding="utf-8") if file.exists() else ""


def test_every_script_that_the_guides_run_can_be_run():
    guides = [REPO / "docs/SELF_HOSTING.md", *(REPO / "api/app/help_docs").glob("*.md")]
    named = {name for g in guides for name in re.findall(r"\./(scripts/[a-z0-9-]+\.sh)", g.read_text(encoding="utf-8"))}
    assert {"scripts/install-vps.sh", "scripts/restore-server.sh"} <= named
    assert [n for n in sorted(named) if not os.access(REPO / n, os.X_OK)] == []


def test_the_installer_refuses_a_processor_without_images(tmp_path):
    installer = (SCRIPTS / "install-vps.sh").read_text(encoding="utf-8")
    check = 'if [ "$DOCKETHALL_REGISTRY" = "ghcr.io' + installer.split('if [ "$DOCKETHALL_REGISTRY" = "ghcr.io', 1)[1].split("\nfi\n", 1)[0] + "\nfi\n"
    settings = {"DOCKETHALL_REGISTRY": "ghcr.io/dockethall/", "DOCKETHALL_PULL_ONLY": "true"}
    for machine, changed, code in (("x86_64", {}, 0), ("aarch64", {}, 0), ("armv7l", {}, 1), ("armv7l", {"DOCKETHALL_PULL_ONLY": "false"}, 0)):
        stub(tmp_path / "bin", "uname", f"echo {machine}")
        assert run(tmp_path / "bin", ["bash", "-c", check], **settings | changed).returncode == code, (machine, changed)


def deploy_services(tmp_path: Path, on_deploy: str, running: bool = True, on_update: str = "", code: int = 0) -> list[str]:
    """The services that deploy.sh updates once more after "docker stack deploy"."""
    text = (SCRIPTS / "deploy.sh").read_text(encoding="utf-8")
    steps = "service_spec() {" + text.split("service_spec() {", 1)[1].split("\necho\necho", 1)[0]
    if running:
        (tmp_path / "spec").write_text("old", encoding="utf-8")
    stub(tmp_path / "bin", "docker", f"""
case "$1 $2" in
  "service inspect") cat "{tmp_path}/spec" ;;
  "stack deploy") {on_deploy} ;;
  "service update") echo "${{@: -1}}" >> "{tmp_path}/calls"; {on_update or "true"} ;;
esac""")
    stub(tmp_path / "bin", "sleep", "true")
    proc = run(tmp_path / "bin", ["bash", "-c", "set -euo pipefail\nSTACK_NAME=s; DEPLOY_FLAGS=(--detach=true); STACK_FILES=(-c x); IMAGE_api=a; IMAGE_web=w\n" + steps])
    assert proc.returncode == code, proc.stderr
    return calls(tmp_path).split()


def test_a_new_version_is_deployed_with_one_update_so_docker_can_roll_back(tmp_path):
    assert deploy_services(tmp_path, f'echo new > "{tmp_path}/spec"') == []


def test_a_rebuilt_image_of_the_same_name_is_still_put_into_service(tmp_path):
    assert deploy_services(tmp_path, "true") == ["s_api", "s_worker", "s_web"]


def test_services_that_were_just_created_are_not_updated_at_once(tmp_path):
    """Docker is still working on them, and may refuse with "update out of sequence"."""
    assert deploy_services(tmp_path, f'echo new > "{tmp_path}/spec"', running=False) == []


def test_an_update_that_docker_refuses_for_the_moment_is_tried_again(tmp_path):
    busy = f'[ "$(wc -l < "{tmp_path}/calls")" -gt 2 ] || {{ echo "rpc error: desc = update out of sequence" >&2; exit 1; }}'
    assert deploy_services(tmp_path, "true", on_update=busy) == ["s_api", "s_api", "s_api", "s_worker", "s_web"]


@pytest.mark.parametrize(("error", "tries"), [("update out of sequence", 5), ("no such image", 1)])
def test_an_update_that_keeps_failing_stops_the_deployment(tmp_path, error, tries):
    assert deploy_services(tmp_path, "true", on_update=f'echo "{error}" >&2; exit 1', code=1) == ["s_api"] * tries


def put_back(tmp_path: Path, rollback: str) -> subprocess.CompletedProcess:
    """The updater's step after the api went back to "old" by itself and the web stayed on the new version."""
    text = (SCRIPTS / "upgrade.sh").read_text(encoding="utf-8")
    step = "put_back() {" + text.split("put_back() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
    for name, version in (("api", "old"), ("web", "new"), ("worker", "new")):
        (tmp_path / f"s_{name}").write_text(version, encoding="utf-8")
    stub(tmp_path / "bin", "docker", f"""
svc="${{@: -1}}"
case "$*" in
  *UpdateStatus*) [ "$svc" = s_api ] && echo rollback_completed || echo completed ;;
  *ContainerSpec.Image*) echo "reg/x:sha-$(cat "{tmp_path}/$svc")" ;;
  "service rollback"*) echo "$svc" >> "{tmp_path}/calls"; {rollback} ;;
  "service ls"*) echo "s_api 1/1"; echo "s_web 1/1" ;;
esac""")
    return run(tmp_path / "bin", ["bash", "-c", step + "FULL_COMMIT=new; put_back s"], DOCKETHALL_UPGRADE_TIMEOUT="0", DOCKETHALL_UPGRADE_POLL_SECONDS="0")


def test_the_web_goes_back_with_the_api(tmp_path):
    proc = put_back(tmp_path, f'echo old > "{tmp_path}/$svc"')
    assert proc.returncode == 0, proc.stderr
    assert calls(tmp_path).split() == ["s_web", "s_worker"]


def test_a_version_that_did_not_come_back_is_not_said_to_be_running(tmp_path):
    proc = put_back(tmp_path, "exit 1")
    assert proc.returncode != 0
    assert "s_web" in proc.stderr


def test_a_second_backup_on_one_day_keeps_the_first(tmp_path):
    for name in ("backup-offsite.sh", "document-storage.sh"):
        text = (SCRIPTS / name).read_text(encoding="utf-8")
        (tmp_path / name).write_text(text.replace("/var/backups", str(tmp_path / "b")).replace("/var/lock", str(tmp_path)), encoding="utf-8")
    stub(tmp_path / "bin", "docker", """
case "$1 $2" in
  "ps -q") echo cid ;;
  "service inspect") echo STORAGE_BACKEND=local ;;
  "exec cid") echo dump ;;
  "cp "*) mkdir -p "$3" ;;
esac""")
    stub(tmp_path / "bin", "restic", f'echo "$*" >> "{tmp_path}/calls"')
    proc = run(tmp_path / "bin", ["bash", tmp_path / "backup-offsite.sh"], RESTIC_REPOSITORY="r", RESTIC_PASSWORD="p")
    assert proc.returncode == 0, proc.stderr
    assert "forget --tag dockethall --keep-daily 14 --keep-within 7d --prune" in calls(tmp_path)


def test_storage_does_not_reserve_space_it_does_not_use():
    assert "-master.volumePreallocate=false" in (REPO / "docker-stack.yml").read_text(encoding="utf-8")


# What a stand-in for curl does to read the address it was given in a file.
ADDRESS = 'while [ "$1" ]; do [ "$1" != --config ] || cat "$2"; shift; done'


def test_an_address_that_must_stay_private_is_not_in_the_list_of_processes(tmp_path):
    stub(tmp_path / "bin", "curl", f"""echo "$*" >> "{tmp_path}/seen"; {ADDRESS} >> "{tmp_path}/calls"; cat >> "{tmp_path}/calls" """)
    script = f'. "{SCRIPTS}/alert.sh"; echo body | call_address \'https://hooks.example.org/se"cr\\et\' --max-time 5 --data-binary @-'
    proc = run(tmp_path / "bin", ["bash", "-c", script])
    assert proc.returncode == 0, proc.stderr
    seen = (tmp_path / "seen").read_text(encoding="utf-8")
    assert "hooks.example.org" not in seen and "--max-time 5 --data-binary @-" in seen
    assert calls(tmp_path) == 'url = "https://hooks.example.org/se\\"cr\\\\et"\nbody\n'


@pytest.mark.parametrize(("ready", "code", "pinged"), [("echo ready", 0, True), ("echo degraded; exit 1", 1, False)])
def test_the_health_check_asks_for_the_database_and_calls_only_when_all_is_well(tmp_path, ready, code, pinged):
    stub(tmp_path / "bin", "docker", f"""
case "$1 $2" in
  "service ls") for s in api web db; do echo "dockethall_$s 1/1"; sleep 0.1; done ;;  # a reader that stops early would end the script
  "ps -q") echo cid ;;
  "exec cid") {ready} ;;
esac""")
    stub(tmp_path / "bin", "curl", f"""echo "$* $({ADDRESS})" >> "{tmp_path}/calls"; echo '{{"status":"ok"}}'""")
    (tmp_path / "health.env").write_text("HEALTH_PING_URL=https://ping.example.org/x\n", encoding="utf-8")
    proc = run(tmp_path / "bin", ["bash", SCRIPTS / "health-check.sh"], HEALTH_ENV_FILE=str(tmp_path / "health.env"), HEALTH_STATE_FILE=str(tmp_path / "failures"), DISK_WARN_PCT="101")
    assert proc.returncode == code, proc.stderr
    assert calls(tmp_path).count('url = "https://ping.example.org/x"') == int(pinged)
    assert ("database" in proc.stderr) == bool(code)


def test_somebody_is_told_of_the_second_failure_in_a_row_and_when_it_is_over(tmp_path):
    """One failure may be the moment of an upgrade, and an email every five minutes is not read."""
    stub(tmp_path / "bin", "docker", f"""
case "$1 $2" in
  "service ls") for s in api web db; do echo "dockethall_$s 1/1"; done ;;
  "ps -q") echo cid ;;
  "exec -i") echo "$7: $(cat)" >> "{tmp_path}/calls" ;;
  "exec cid") cat "{tmp_path}/ready"; ! grep -q closed "{tmp_path}/ready" ;;
esac""")
    stub(tmp_path / "bin", "curl", f"""
case "$({ADDRESS})" in *hooks*) cat >> "$HOOKS" ;; *) echo '{{"status":"ok"}}' ;; esac""")
    (tmp_path / "health.env").write_text("ALERT_WEBHOOK_URL=https://hooks.example.org/x\n", encoding="utf-8")
    told = []
    for ready in ("ready", "closed", "closed", "closed", "ready", "closed", "ready"):
        (tmp_path / "ready").write_text(ready, encoding="utf-8")
        run(
            tmp_path / "bin", ["bash", SCRIPTS / "health-check.sh"], HEALTH_ENV_FILE=str(tmp_path / "health.env"),
            HEALTH_STATE_FILE=str(tmp_path / "failures"), HOOKS=str(tmp_path / "hooks"), DISK_WARN_PCT="101",
        )
        told.append(calls(tmp_path).count("\n") if (tmp_path / "calls").exists() else 0)
    assert told == [0, 0, 1, 1, 2, 2, 2]
    assert calls(tmp_path).splitlines()[0].startswith("The health check failed: the site is not ready")
    assert (tmp_path / "hooks").read_text(encoding="utf-8").count('{"text": "') == 2


@pytest.mark.parametrize("works", [True, False])
def test_a_failed_nightly_backup_is_told_and_a_good_one_is_reported(tmp_path, works):
    for name in ("backup-all.sh", "alert.sh"):
        (tmp_path / name).write_text((SCRIPTS / name).read_text(encoding="utf-8"), encoding="utf-8")
    stub(tmp_path, "backup-offsite.sh", f"exit {0 if works else 1}")
    stub(tmp_path / "bin", "docker", f"""
case "$1 $2" in
  "ps -q") echo cid ;;
  "exec -i") echo "$7: $(cat)" >> "{tmp_path}/calls" ;;
esac""")
    stub(tmp_path / "bin", "curl", f'echo "$({ADDRESS})" >> "{tmp_path}/calls"')
    proc = run(
        tmp_path / "bin", ["bash", tmp_path / "backup-all.sh"], STACKS_DIR=str(tmp_path / "none"), STACK_NAME="oak",
        BACKUP_PING_URL="https://ping.example.org/b", ALERT_ENV_FILE=str(tmp_path / "none"),
    )
    assert proc.returncode == (0 if works else 1)
    assert ("https://ping.example.org/b" in calls(tmp_path)) == works
    assert ("The nightly backup failed: No backup was made for: oak." in calls(tmp_path)) != works


def make_backup(folder: Path, inside: str = "records/a.txt", key: bool = True) -> Path:
    folder.mkdir()
    (folder / "postgres.dump").write_text("dump", encoding="utf-8")
    document = folder / "document"
    document.write_text("text", encoding="utf-8")
    with tarfile.open(folder / "storage_data.tar.gz", "w:gz") as tar:
        tar.add(document, arcname=f"./{inside}")
    document.unlink()
    if key:
        (folder / "secrets_encryption_key.key").write_text("the-old-key\n", encoding="utf-8")
    sums = [f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in sorted(folder.iterdir())]
    (folder / "SHA256SUMS").write_text("".join(sums), encoding="utf-8")
    return folder


def restore(
    tmp_path: Path, *args: str, pg_restore: str = "cat >/dev/null", check: int = 0, storage: str = "STORAGE_BACKEND=local", fails: str = "", **given: str,
) -> subprocess.CompletedProcess:
    """Run the script in a copy of the scripts folder, with a Docker that writes down what it is told and refuses what "fails" names."""
    folder = tmp_path / "scripts"
    folder.mkdir(exist_ok=True)
    text = (SCRIPTS / "restore-server.sh").read_text(encoding="utf-8").replace("/etc/dockethall", str(tmp_path / "etc"))
    (folder / "restore-server.sh").write_text(text, encoding="utf-8")
    (folder / "document-storage.sh").write_text((SCRIPTS / "document-storage.sh").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "etc").mkdir(exist_ok=True)
    stub(folder, "check-stored-data.sh", f"exit {check}")
    stub(folder, "deploy.sh", f'echo "deploy ${{STORAGE_BACKEND:-as before}} $STACK_NAME" >> "{tmp_path}/calls"; [ "{fails}" != deploy ]')
    stub(folder, "health-check.sh", "exit 0")
    stub(tmp_path / "bin", "docker", f"""
echo "$*" >> "{tmp_path}/calls"
if [ -n "{fails}" ] && [[ "$*" == *"{fails}"* ]]; then exit 1; fi
case "$*" in
  "ps -q"*) case "$*" in *_db*) echo db ;; *) grep -q "scale.*_api=0" "{tmp_path}/calls" || echo api ;; esac ;;
  *PublishedPort*) echo "8080 " ;;
  "service inspect"*) printf '%s\\n' {storage} ;;
  *pg_restore*) {pg_restore} ;;
  "secret create"*) echo "key $(cat)" >> "{tmp_path}/calls" ;;
  "run "*) cat >/dev/null ;;
esac""")
    return run(tmp_path / "bin", ["bash", "scripts/restore-server.sh", *args], cwd=tmp_path, RESTORE_WORK_DIR=str(tmp_path / "work"), **given)


def replaced(tmp_path: Path) -> bool:
    return any(done in calls(tmp_path) for done in ("scale", "secret rm", "EXISTS dockethall WITH", "RENAME", "deploy"))


def test_a_restore_sets_the_old_key_and_the_owner_of_the_files(tmp_path):
    make_backup(tmp_path / "backup")
    proc = restore(tmp_path, "--yes", "backup")  # named from the folder it is called in
    assert proc.returncode == 0, proc.stderr
    done = calls(tmp_path)
    order = [done.index(step) for step in (
        "pg_restore", "service scale", "secret rm secrets_encryption_key", "key the-old-key", "RENAME TO dockethall", "chown -R 10001:", "deploy local",
    )]
    assert order == sorted(order)
    assert (tmp_path / "etc" / "secrets_encryption_key.key").read_text(encoding="utf-8") == "the-old-key\n"
    assert list((tmp_path / "work").iterdir()) == []


@pytest.mark.parametrize(("backup", "options", "told"), [
    ({"key": False}, {}, "--key FILE"),
    ({"inside": "filerldb2/x"}, {}, "STORAGE_BACKEND=s3"),
    ({}, {"pg_restore": "exit 1"}, "could not be restored"),
    ({}, {"check": 3}, "cannot use this backup"),
    ({}, {"check": 1}, "could not check it"),
])
def test_a_backup_that_cannot_be_used_changes_nothing(tmp_path, backup, options, told):
    make_backup(tmp_path / "backup", **backup)
    proc = restore(tmp_path, "--yes", "backup", **options)
    assert proc.returncode != 0
    assert told in proc.stderr
    assert "Nothing was changed" in proc.stderr
    assert not replaced(tmp_path)


@pytest.mark.parametrize(("args", "code"), [(["image"], 0), (["image", "dockethall_restore"], 1)])
def test_only_an_upgrade_goes_on_when_the_records_cannot_be_checked(tmp_path, args, code):
    stub(tmp_path / "bin", "docker", """
case "$1" in
  ps) echo api ;;
  inspect) echo POSTGRES_PASSWORD_FILE=/run/secrets/x ;;
  exec) echo password ;;
  run) exit 1 ;;
esac""")
    proc = run(tmp_path / "bin", ["bash", SCRIPTS / "check-stored-data.sh", *args])
    assert proc.returncode == code, proc.stderr
    assert "could not be checked" in proc.stderr


def test_a_damaged_backup_and_a_missing_yes_change_nothing(tmp_path):
    folder = make_backup(tmp_path / "backup")
    proc = restore(tmp_path, "backup")
    assert proc.returncode != 0
    assert "Not confirmed" in proc.stderr
    (folder / "postgres.dump").write_text("other", encoding="utf-8")
    proc = run(tmp_path / "bin", ["bash", tmp_path / "scripts/restore-server.sh", "--yes", folder], RESTORE_WORK_DIR=str(tmp_path / "work"))
    assert proc.returncode != 0
    assert "damaged" in proc.stderr
    assert not replaced(tmp_path)


@pytest.mark.parametrize("fails", ["secret create", "RENAME TO", "deploy"])
def test_a_restore_that_stops_part_way_says_so_and_can_be_run_again(tmp_path, fails):
    make_backup(tmp_path / "backup")
    proc = restore(tmp_path, "--yes", "backup", fails=fails)
    assert proc.returncode != 0
    assert "the site is off" in proc.stderr and "run the same command again" in proc.stderr
    assert "Nothing was changed" not in proc.stderr
    before = len(calls(tmp_path))
    proc = restore(tmp_path, "--yes", "backup")
    assert proc.returncode == 0, proc.stderr
    again = calls(tmp_path)[before:]
    assert [step for step in ("pg_restore", "key the-old-key", "RENAME TO dockethall", "chown -R 10001:", "deploy local") if step not in again] == []


@pytest.mark.parametrize(("saved", "secret"), [(None, "northfield_secrets_encryption_key"), ("DOCKETHALL_SECRET_PREFIX=nf_\n", "nf_secrets_encryption_key")])
def test_restoring_another_city_touches_only_that_city(tmp_path, saved, secret):
    make_backup(tmp_path / "backup")
    if saved:
        (tmp_path / "etc" / "stacks").mkdir(parents=True)
        (tmp_path / "etc" / "stacks" / "northfield.env").write_text(saved, encoding="utf-8")
    refused = restore(tmp_path, "backup", STACK_NAME="northfield", typed="dockethall\n")
    assert refused.returncode != 0 and "Not confirmed" in refused.stderr
    assert not replaced(tmp_path)
    proc = restore(tmp_path, "backup", STACK_NAME="northfield", typed="northfield\n")
    assert proc.returncode == 0, proc.stderr
    done = calls(tmp_path)
    assert f"secret create {secret} -" in done and "northfield_records_data:/to" in done and "deploy local northfield" in done
    assert "northfield_api=0" in done and "northfield_worker=0" in done
    assert not re.search(r"dockethall_(api|worker|web|db|records_data)", done)
    assert (tmp_path / "etc" / f"{secret}.key").read_text(encoding="utf-8") == "the-old-key\n"


def test_the_newest_backup_of_the_city_is_fetched_with_the_settings_of_the_nightly_job(tmp_path):
    folder = make_backup(tmp_path / "backup")
    documents = folder / "storage_data"  # restic keeps the documents as files
    (documents / "records").mkdir(parents=True)
    (documents / "records" / "a.txt").write_text("text", encoding="utf-8")
    (folder / "storage_data.tar.gz").unlink()
    (folder / "SHA256SUMS").unlink()
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc" / "backup.env").write_text("RESTIC_REPOSITORY=s3:kept\nRESTIC_PASSWORD=secret\n", encoding="utf-8")
    stub(tmp_path / "bin", "restic", f"""
echo "restic $RESTIC_REPOSITORY $RESTIC_PASSWORD $*" >> "{tmp_path}/calls"
mkdir -p "${{@: -1}}/var/backups" && cp -R "{folder}" "${{@: -1}}/var/backups/" """)
    proc = restore(tmp_path, "--yes", "latest", STACK_NAME="northfield")
    assert proc.returncode == 0, proc.stderr
    assert "restic s3:kept secret restore latest --tag northfield --target" in calls(tmp_path)
    assert "key the-old-key" in calls(tmp_path)
    proc = restore(tmp_path, "--yes", "0a1b2c3d", RESTIC_REPOSITORY="given")
    assert proc.returncode == 0, proc.stderr
    assert "restic given secret restore 0a1b2c3d --target" in calls(tmp_path)


def test_an_encrypted_backup_is_opened_with_its_passphrase(tmp_path):
    folder = make_backup(tmp_path / "backup")
    inside = sorted(folder.iterdir())
    with tarfile.open(folder / "backup.tar.gpg", "w") as tar:
        for file in inside:
            tar.add(file, arcname=file.name)
    for file in inside:
        file.unlink()
    stub(tmp_path / "bin", "gpg", '[ "$(cat <&3)" = right ] && cat "${@: -1}"')
    (tmp_path / "passphrase").write_text("wrong\n", encoding="utf-8")
    proc = restore(tmp_path, "--yes", "backup", BACKUP_GPG_PASSPHRASE_FILE=str(tmp_path / "passphrase"))
    assert proc.returncode != 0
    assert "the passphrase is wrong" in proc.stderr and "Nothing was changed" in proc.stderr
    assert not replaced(tmp_path)
    (tmp_path / "passphrase").write_text("right\n", encoding="utf-8")
    proc = restore(tmp_path, "--yes", "backup", BACKUP_GPG_PASSPHRASE_FILE=str(tmp_path / "passphrase"))
    assert proc.returncode == 0, proc.stderr
    assert "key the-old-key" in calls(tmp_path) and "deploy local" in calls(tmp_path)


def test_documents_go_back_to_where_the_server_keeps_them(tmp_path):
    make_backup(tmp_path / "backup", inside="filerldb2/x")
    proc = restore(tmp_path, "--yes", "backup", storage="STORAGE_BACKEND=s3 S3_ENDPOINT=http://seaweedfs:8333")
    assert proc.returncode == 0, proc.stderr
    done = calls(tmp_path)
    assert done.index("dockethall_seaweedfs=0") < done.index("chown -R 0:0 /to")
    assert "dockethall_seaweedfs_data:/to" in done and "deploy as before" in done and "records_data" not in done


def test_documents_that_are_kept_elsewhere_are_left_alone(tmp_path):
    make_backup(tmp_path / "backup")
    proc = restore(tmp_path, "--yes", "backup", storage="STORAGE_BACKEND=s3 S3_ENDPOINT=https://s3.example.org")
    assert proc.returncode == 0, proc.stderr
    assert "stored at s3.example.org, and are not restored" in proc.stderr
    assert "RENAME TO dockethall" in calls(tmp_path) and ":/to" not in calls(tmp_path)


def test_a_backup_without_its_key_takes_the_one_that_is_given(tmp_path):
    make_backup(tmp_path / "backup", key=False)
    (tmp_path / "old.key").write_text("their-key\n", encoding="utf-8")
    proc = restore(tmp_path, "--yes", "--key", "old.key", "backup")
    assert proc.returncode == 0, proc.stderr
    assert "key their-key" in calls(tmp_path)
    assert (tmp_path / "etc" / "secrets_encryption_key.key").read_text(encoding="utf-8") == "their-key\n"


def test_the_key_of_the_server_can_be_kept(tmp_path):
    make_backup(tmp_path / "backup", key=False)
    proc = restore(tmp_path, "--yes", "--keep-key", "backup")
    assert proc.returncode == 0, proc.stderr
    assert "RENAME TO dockethall" in calls(tmp_path) and "secret" not in calls(tmp_path)
    assert list((tmp_path / "etc").iterdir()) == []


@pytest.mark.parametrize(("port", "stops"), [("8080", True), ("8090", False)])
def test_a_new_stack_does_not_start_beside_the_site_on_its_port(tmp_path, port, stops):
    text = (SCRIPTS / "deploy.sh").read_text(encoding="utf-8")
    check = text.split("# A stack that is not here yet", 1)[1].split("# 2. Secrets", 1)[0]
    stub(tmp_path / "bin", "docker", """
case "$*" in
  "service inspect new_web") exit 1 ;;
  "service ls -q") echo id1; echo id2 ;;
  "service inspect"*"id1 id2") echo "old_db"; echo "old_web 8080" ;;
esac""")
    proc = run(tmp_path / "bin", ["bash", "-c", "set -euo pipefail\n#" + check + "echo goes on"], STACK_NAME="new", DOCKETHALL_PORT=port)
    assert (proc.returncode != 0) == stops, proc.stderr
    assert ("old_web" in proc.stderr) == stops
