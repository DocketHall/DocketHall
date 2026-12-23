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

"""Settings read from the environment, for any module to use. Imports nothing from the app."""
import hmac
import os


def is_managed_hosting() -> bool:
    """Return True when infrastructure (SMTP, S3, Gemini, Google Cloud) is managed by the host."""
    return os.environ.get("MANAGED_HOSTING", "").strip().lower() in ("1", "true", "yes")


def read_env_or_file(name: str) -> str:
    file_path = os.environ.get(f"{name}_FILE", "").strip()
    if file_path and os.path.isfile(file_path):
        try:
            with open(file_path, encoding="utf-8") as fh:
                val = fh.read().strip()
                if val:
                    return val
        except OSError:
            pass
    return os.environ.get(name, "").strip()


def constant_time_equal(a: str, b: str) -> bool:
    """compare_digest() raises on non-ASCII str, so always compare encoded bytes."""
    return hmac.compare_digest(a.encode("utf-8", "surrogatepass"), b.encode("utf-8", "surrogatepass"))
