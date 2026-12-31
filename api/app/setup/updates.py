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

"""System version check and host-assisted upgrade trigger endpoints."""
from datetime import datetime, UTC
import contextlib
import json
import logging
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request

from fastapi import APIRouter, Depends, HTTPException

from ..other_sites import http_client
from ..env import settings as env_settings
from ..audit import record_event
from ..auth.sessions import require_infra_admin, require_recent_reauth
from ..auth.config import require_not_demo_mode
from ..answers import Answer

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/system", tags=["system"])

UPGRADE_DIR = env_settings.dockethall_upgrade_dir
GITHUB_REPO = env_settings.dockethall_github_repo.strip()
_GITHUB_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


class RecentCommitOut(Answer):
    sha: str
    full_sha: str
    message: str
    date: str
    url: str


class UpgradeStatusOut(Answer):
    """As this file or ``scripts/upgrade.sh`` on the server wrote it last."""

    state: str | None = None
    message: str | None = None
    requested_by: str | None = None
    requested_at: str | None = None
    updated_at: str | None = None
    interrupted: bool | None = None


class UpgradeQueuedOut(Answer):
    queued: bool
    upgrade_status: UpgradeStatusOut


class SystemUpdateInfoOut(Answer):
    repo: str
    current_commit: str
    latest_commit: str
    latest_message: str
    latest_date: str
    update_available: bool
    recent_commits: list[RecentCommitOut]
    github_error: str
    upgrade_supported: bool
    upgrade_status: UpgradeStatusOut


def _current_commit() -> str:
    raw = env_settings.dockethall_commit.strip()
    return raw[:7] if raw and raw != "unknown" else "unknown"


# The host updater always writes a final state; one this old was cut off by a reboot or a kill.
_UPGRADE_STALE_SECONDS = 3600


def _read_upgrade_state() -> tuple[bool, dict]:
    supported = (
        os.path.isdir(UPGRADE_DIR)
        and os.access(UPGRADE_DIR, os.W_OK)
        and os.path.exists(os.path.join(UPGRADE_DIR, ".host-watcher-enabled"))
    )
    status_path = os.path.join(UPGRADE_DIR, "status.json")
    status_data: dict = {"state": "idle"}
    s_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(status_path, s_flags)
        with os.fdopen(fd, "r", encoding="utf-8") as f:
            age = time.time() - os.fstat(f.fileno()).st_mtime
            loaded = json.load(f)
            if isinstance(loaded, dict):
                status_data = loaded
        if status_data.get("state") in ("queued", "running") and age > _UPGRADE_STALE_SECONDS:
            status_data = {
                **status_data,
                "state": "failed",
                "message": "The last upgrade stopped before it finished. Check /var/log/dockethall/upgrade.log on the server, then try again.",
                "interrupted": True,
            }
    except Exception:
        logger.warning("Could not read the upgrade status", exc_info=True)
    return supported, status_data


def _fetch_github_commits(repo: str) -> tuple[list[dict], str]:
    if not repo or not _GITHUB_REPO_RE.fullmatch(repo) or ".." in repo:
        return [], "Invalid GitHub repository configured"
    url = f"https://api.github.com/repos/{repo}/commits?per_page=5"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "DocketHall-Updater",
        },
    )
    try:
        with http_client.vendor_urlopen(http_client.GITHUB, req) as resp:
            raw_bytes = resp.read(1024 * 1024 + 1)
            if len(raw_bytes) > 1024 * 1024:
                return [], "GitHub API response exceeded size limit"
            raw = json.loads(raw_bytes.decode("utf-8"))
        commits = []
        for item in raw if isinstance(raw, list) else []:
            sha = str(item.get("sha") or "")
            commit_info = item.get("commit") or {}
            msg = str(commit_info.get("message") or "").splitlines()[0]
            date_str = str((commit_info.get("author") or {}).get("date") or "")
            commits.append({
                "sha": sha[:7],
                "full_sha": sha,
                "message": msg,
                "date": date_str,
                "url": item.get("html_url") or "",
            })
        return commits, ""
    except urllib.error.HTTPError as e:
        return [], f"GitHub API HTTP {e.code}"
    except Exception:
        logger.warning("Unable to reach GitHub API for repo %s", repo, exc_info=True)
        return [], "Unable to reach GitHub API"


# The page polls while an upgrade runs; GitHub allows only 60 anonymous requests an hour.
_COMMITS_TTL_SECONDS = 300
_COMMITS_ERROR_TTL_SECONDS = 60
_commits_cache: dict[str, tuple[float, tuple[list[dict], str]]] = {}
_commits_lock = threading.Lock()


def _cached_github_commits(repo: str) -> tuple[list[dict], str]:
    with _commits_lock:
        hit = _commits_cache.get(repo)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        result = _fetch_github_commits(repo)
        ttl = _COMMITS_ERROR_TTL_SECONDS if result[1] else _COMMITS_TTL_SECONDS
        _commits_cache[repo] = (time.monotonic() + ttl, result)
        return result


@router.get("/updates", response_model=SystemUpdateInfoOut, response_model_exclude_unset=True)
def get_system_updates(_: dict = Depends(require_infra_admin)):
    current = _current_commit()
    commits, gh_error = _cached_github_commits(GITHUB_REPO)
    latest = commits[0]["sha"] if commits else ""
    update_available = bool(latest and current != "unknown" and latest != current)
    supported, upgrade_status = _read_upgrade_state()
    return {
        "repo": GITHUB_REPO,
        "current_commit": current,
        "latest_commit": latest or "unknown",
        "latest_message": commits[0]["message"] if commits else "",
        "latest_date": commits[0]["date"] if commits else "",
        "update_available": update_available,
        "recent_commits": commits,
        "github_error": gh_error,
        "upgrade_supported": supported,
        "upgrade_status": upgrade_status,
    }


@router.post("/upgrade", response_model=UpgradeQueuedOut, response_model_exclude_unset=True)
def trigger_system_upgrade(
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("System upgrade")
    supported, cur_status = _read_upgrade_state()
    if not supported:
        raise HTTPException(
            status_code=400,
            detail="In-app upgrades require the host systemd updater (installed automatically by scripts/install-vps.sh).",
        )
    if cur_status.get("state") in ("queued", "running"):
        raise HTTPException(status_code=409, detail="An upgrade is already in progress.")

    now_iso = datetime.now(UTC).isoformat()
    req_payload = {
        "requested_by": user.get("username", "admin"),
        "requested_at": now_iso,
    }
    status_payload = {
        "state": "queued",
        "requested_by": user.get("username", "admin"),
        "requested_at": now_iso,
        "message": "Upgrade queued for host updater...",
    }
    req_path = os.path.join(UPGRADE_DIR, "request.json")
    status_path = os.path.join(UPGRADE_DIR, "status.json")
    if cur_status.get("interrupted") and os.path.lexists(req_path):
        os.unlink(req_path)
    if os.path.lexists(req_path):
        raise HTTPException(status_code=409, detail="An upgrade is already in progress.")

    s_fd, status_tmp = tempfile.mkstemp(prefix=".status-", suffix=".tmp", dir=UPGRADE_DIR)
    r_fd, req_tmp = tempfile.mkstemp(prefix=".request-", suffix=".tmp", dir=UPGRADE_DIR)
    try:
        os.chmod(status_tmp, 0o640)
        with os.fdopen(s_fd, "w", encoding="utf-8") as f:
            json.dump(status_payload, f)
        os.chmod(req_tmp, 0o600)
        with os.fdopen(r_fd, "w", encoding="utf-8") as f:
            json.dump(req_payload, f)
        os.replace(status_tmp, status_path)
        try:
            os.link(req_tmp, req_path)
        except FileExistsError:
            raise HTTPException(status_code=409, detail="An upgrade is already in progress.") from None
    finally:
        for tmp in (status_tmp, req_tmp):
            if os.path.lexists(tmp):
                with contextlib.suppress(OSError):
                    os.unlink(tmp)
    record_event(user.get("username", "admin"), "system.upgrade_requested", "system", "upgrade", "Requested in-app DocketHall upgrade")
    return {"queued": True, "upgrade_status": status_payload}
