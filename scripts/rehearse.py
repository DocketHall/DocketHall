#!/usr/bin/env python3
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

"""Fills a throwaway DocketHall server for a deployment rehearsal, and checks that everything is still there afterwards.

Never run it on a real city's server: it adds sample records and changes the administrator's password.
docs/DEPLOYMENT_REHEARSAL.md says when to run what; the "Deployment rehearsal" workflow runs the same commands.

    sudo python3 rehearse.py fill --url https://rehearsal.example.org      a file, and two-factor sign-in
    sudo python3 rehearse.py check --url https://rehearsal.example.org     sign in with both factors, open the file
    sudo python3 rehearse.py upgrade --url ... --expect succeeded          ask for an upgrade as an administrator does
    sudo python3 rehearse.py record before.json                            every table and stored file
    sudo python3 rehearse.py compare before.json [--upgraded]              what has changed since

What it needs to sign in again is kept in rehearsal.json. Take that file along to the server a backup is restored on.
It uses only Python's own library, and the Python 3.10 of Ubuntu 22.04.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.cookiejar
import json
import os
from pathlib import Path
import secrets
import ssl
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request

STEP = 30  # seconds that a two-factor code lasts
STATUS = Path("/var/lib/dockethall-upgrade/status.json")
FIRST_PASSWORD = Path("/etc/dockethall/initial-admin-password")
FILE_TEXT = "Made up for a deployment rehearsal.\n"

# A running site writes these by itself or at every sign-in, so they differ a moment after a backup.
WRITTEN_ALL_THE_TIME: dict[str, str] = {}
# Which modules are switched on. When a new version makes one module of two, one row goes (licensing went into permits).
MERGED_BY_UPGRADES = {"core_modules"}


def totp_code(secret: str, step: int) -> str:
    """The six digits an authenticator app shows in this step (RFC 6238)."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    start = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[start:start + 4])[0] & 0x7FFFFFFF) % 1_000_000:06}"


class Site:
    """The site as a browser sees it, with what is remembered about it between runs."""

    def __init__(self, url: str, state: Path, ca: str | None) -> None:
        self.url, self.state_file = url.rstrip("/"), state
        self.state: dict = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=ca)),
        )

    def save(self, **values: object) -> None:
        self.state.update(values)
        with open(os.open(self.state_file, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(self.state, f)

    def send(self, method: str, path: str, body: bytes | None = None, kind: str = "application/json") -> bytes:
        request = urllib.request.Request(
            self.url + path, data=body, method=method, headers={"X-Requested-With": "fetch", "Content-Type": kind}
        )
        try:
            with self.opener.open(request, timeout=120) as answer:
                return answer.read()
        except urllib.error.HTTPError as error:
            sys.exit(f"{method} {path} was refused ({error.code}): {error.read(2000).decode(errors='replace')}")

    def post(self, path: str, **body: object) -> dict:
        return json.loads(self.send("POST", path, json.dumps(body).encode()))

    def wait(self, seconds: int = 600) -> None:
        """Until the site answers through the web server in front of it."""
        end, problem = time.monotonic() + seconds, ""
        while time.monotonic() < end:
            try:
                with self.opener.open(self.url + "/api/health", timeout=10) as answer:
                    if answer.status == 200:
                        return
            except OSError as error:
                problem = str(error)
            time.sleep(3)
        sys.exit(f"{self.url} did not answer within {seconds} seconds: {problem}")

    def next_code(self) -> str:
        """A code that was not used before: the site takes each only once."""
        while time.time() // STEP <= self.state.get("last_step", 0):
            time.sleep(1)
        step = int(time.time() // STEP)
        self.save(last_step=step)
        return totp_code(self.state["totp_secret"], step)

    def sign_in(self) -> None:
        self.wait()
        self.post("/api/login", username="admin", password=self.state["password"], totp_code=self.next_code())


def fill(site: Site) -> None:
    if site.state:
        sys.exit(f"{site.state_file} exists, so this site was filled before. Use check.")
    site.wait()
    first, password = FIRST_PASSWORD.read_text(encoding="utf-8").strip(), secrets.token_urlsafe(18)
    site.post("/api/login", username="admin", password=first)
    site.post("/api/change-password", current_password=first, new_password=password)
    site.save(password=password)
    added = site.post("/api/backup/seed-demo")["seeded"]
    if not any(added.values()):
        sys.exit("The site added no sample records.")

    record = site.post("/api/records", title="Rehearsal record", category="Resolution")
    boundary = secrets.token_hex(16)
    content = f"{FILE_TEXT}{secrets.token_hex(16)}\n".encode()
    form = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="rehearsal.txt"\r\n'
        "Content-Type: text/plain\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    saved = json.loads(site.send("POST", f"/api/records/{record['id']}/files", form, f"multipart/form-data; boundary={boundary}"))
    site.save(file_id=saved["files"][0]["id"], file_sha256=hashlib.sha256(content).hexdigest())

    site.save(totp_secret=site.post("/api/auth/totp/setup")["secret"])
    site.post("/api/auth/totp/enable", code=site.next_code(), password=password)
    print(f"Added sample records, a file and two-factor sign-in. To sign in again: {site.state_file}")


def check(site: Site) -> None:
    site.wait()
    try:
        request = urllib.request.Request(
            site.url + "/api/login", method="POST", headers={"X-Requested-With": "fetch", "Content-Type": "application/json"},
            data=json.dumps({"username": "admin", "password": site.state["password"]}).encode(),
        )
        site.opener.open(request, timeout=60).close()
    except urllib.error.HTTPError as error:
        if error.code != 401:
            sys.exit(f"Signing in without a code gave {error.code}, not 401.")
    else:
        sys.exit("The password alone was enough to sign in: two-factor sign-in is off.")
    site.sign_in()
    content = site.send("GET", f"/api/records/files/{site.state['file_id']}/download")
    if hashlib.sha256(content).hexdigest() != site.state["file_sha256"]:
        sys.exit("The file opened, but it is not the one that was added.")
    print("Signed in with two factors, and opened the file.")


def upgrade(site: Site, expect: str, says: str, minutes: int) -> None:
    """Ask for it on the site, and wait for what the updater on the server makes of it."""
    site.sign_in()
    site.post("/api/system/upgrade")
    end, status = time.monotonic() + minutes * 60, {"state": "queued"}
    while status["state"] in ("queued", "running"):
        if time.monotonic() > end:
            sys.exit(f"The upgrade did not end within {minutes} minutes: {status}")
        time.sleep(3)
        status = json.loads(STATUS.read_text(encoding="utf-8"))
    print(f"{status['state']}: {status['message']}")
    if status["state"] != expect or says not in status["message"]:
        sys.exit(f"Expected: {expect}: {says}")


def container(service: str) -> str:
    stack = os.environ.get("STACK_NAME", "dockethall")
    found = subprocess.run(
        ["docker", "ps", "-q", "--filter", f"label=com.docker.swarm.service.name={stack}_{service}", "--filter", "status=running"],
        check=True, capture_output=True, text=True,
    ).stdout.split()
    if not found:
        sys.exit(f"{stack}_{service} is not running on this server.")
    return found[0]


def run_in(service: str, *command: str) -> list[str]:
    done = subprocess.run(["docker", "exec", container(service), *command], capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"{command[0]} failed in {service}: {done.stderr}")
    return done.stdout.splitlines()


def query(text: str) -> list[str]:
    return run_in("db", "psql", "-U", "dockethall", "-d", "dockethall", "-v", "ON_ERROR_STOP=1", "-qAtc", text)


def what_is_stored() -> dict[str, dict]:
    """Of every table the number of rows and a checksum of them, and the checksum of every stored file."""
    names = query(
        "SELECT format('%I.%I', schemaname, tablename) FROM pg_tables"
        " WHERE schemaname NOT IN ('pg_catalog', 'information_schema') ORDER BY 1"
    )
    rows = query(" UNION ALL ".join(
        f"SELECT '{name}', count(*), coalesce(md5(string_agg(md5(t::text), '' ORDER BY md5(t::text))), '') FROM {name} t"
        for name in names
    ))
    tables = {}
    for name, count, checksum in (row.rsplit("|", 2) for row in rows):
        tables[name] = {"rows": int(count), "checksum": checksum}
    files = {}
    for line in run_in("api", "find", "/data/records", "-type", "f", "-exec", "sha256sum", "{}", "+"):
        checksum, _, path = line.partition("  ")
        files[path] = checksum
    if not files or not any(table["rows"] for table in tables.values()):
        sys.exit("There are no rows or no files, so a comparison would show nothing.")
    return {"tables": tables, "files": files}


def differences(before: dict[str, dict], now: dict[str, dict], upgraded: bool) -> list[str]:
    """After a restore everything must be the same. An upgrade may change rows and add some, but lose none."""
    found = []
    left_out = {*WRITTEN_ALL_THE_TIME, *(MERGED_BY_UPGRADES if upgraded else ())}
    for name, was in before["tables"].items():
        if name.partition(".")[2] in left_out:
            continue
        table = now["tables"].get(name)
        if table is None:
            found.append(f"{name} is gone, with {was['rows']} rows")
        elif table["rows"] < was["rows"] or (not upgraded and table["rows"] != was["rows"]):
            found.append(f"{name} had {was['rows']} rows and has {table['rows']}")
        elif not upgraded and table["checksum"] != was["checksum"]:
            found.append(f"{name} has other content in its {was['rows']} rows")
    if not upgraded:
        found += [f"{name} is new" for name in now["tables"] if name not in before["tables"]]
        found += [f"{path} is new" for path in now["files"] if path not in before["files"]]
    for path, checksum in before["files"].items():
        if path not in now["files"]:
            found.append(f"{path} is gone")
        elif now["files"][path] != checksum:
            found.append(f"{path} has other content")
    return found


def compare(file: Path, upgraded: bool) -> None:
    before, now = json.loads(file.read_text(encoding="utf-8")), what_is_stored()
    if found := differences(before, now, upgraded):
        sys.exit("Not as it was:\n" + "\n".join(f"  {line}" for line in found))
    rows = sum(table["rows"] for table in now["tables"].values())
    print(f"Nothing is missing: {len(now['tables'])} tables with {rows} rows, and {len(now['files'])} files.")


def arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("fill", "check", "upgrade"):
        command = commands.add_parser(name)
        command.add_argument("--url", required=True, help="the site's address")
        command.add_argument("--state", type=Path, default=Path("rehearsal.json"), help="where to keep what signing in needs")
        command.add_argument("--ca", help="certificate authority to trust, for a site without a public certificate")
        if name == "upgrade":
            command.add_argument("--expect", choices=("succeeded", "failed"), required=True)
            command.add_argument("--says", default="", help="what the message must contain")
            command.add_argument("--minutes", type=int, default=30)
    commands.add_parser("record").add_argument("file", type=Path)
    command = commands.add_parser("compare")
    command.add_argument("file", type=Path)
    command.add_argument("--upgraded", action="store_true", help="rows may have changed or been added, but none lost")
    return parser


def main() -> None:
    args = arguments().parse_args()
    if args.command == "record":
        args.file.write_text(json.dumps(what_is_stored(), indent=1), encoding="utf-8")
    elif args.command == "compare":
        compare(args.file, args.upgraded)
    else:
        site = Site(args.url, args.state, args.ca)
        if args.command == "fill":
            fill(site)
        elif args.command == "check":
            check(site)
        else:
            upgrade(site, args.expect, args.says, args.minutes)


if __name__ == "__main__":
    main()
