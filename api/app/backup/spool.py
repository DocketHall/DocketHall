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

"""Where archives are written while they are made or restored."""
import os
import time

from ..env import settings as env_settings


SPOOL_PREFIX = "dockethall-backup-"


def spool_dir() -> str | None:
    """Disk-backed directory for archives in progress, or None for the system default.

    /tmp is memory-backed in the container, so a large archive there counts against the
    API's memory limit. The records volume is real disk.
    """
    configured = env_settings.backup_spool_dir.strip()
    records_dir = (env_settings.local_records_dir or "").strip()
    candidates = [configured] if configured else []
    if records_dir and os.path.isdir(records_dir):
        # A sibling of the storage bucket directories, so it is never listed as a stored file.
        candidates.append(os.path.join(records_dir, ".backup-spool"))
    for path in candidates:
        try:
            os.makedirs(path, mode=0o700, exist_ok=True)
        except OSError:
            continue
        if os.access(path, os.W_OK | os.X_OK):
            _remove_stale_spool_files(path)
            return path
    return None


def _remove_stale_spool_files(path: str) -> None:
    """Delete archives left behind by a process that was killed part way."""
    cutoff = time.time() - 24 * 3600
    try:
        entries = list(os.scandir(path))
    except OSError:
        return
    for entry in entries:
        try:
            if entry.name.startswith(SPOOL_PREFIX) and entry.stat().st_mtime < cutoff:
                os.unlink(entry.path)
        except OSError:
            continue
