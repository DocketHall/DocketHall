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

"""The passwords, keys and two-factor settings an archive leaves out.

Making an archive notes their names, never their values. Restoring one keeps those this server
already has, and lists the rest so that somebody can enter them again.
"""
import re

from ..db.rows import Conn


SECRET_KEY_RE = re.compile(r"(secret|password|passwd|token|api_key|apikey|private_key|access_key)", re.IGNORECASE)

# Checked here or used to lock a file, and never sent anywhere, so safe to keep whatever the settings say.
_NEVER_SENT = {"webhook_secret", "archive_password"}

# Settings that say where, or as whom, a key is sent. A saved key is kept only while these are unchanged,
# so that an archive cannot point it at another server.
_DESTINATION_RE = re.compile(r"url|host|endpoint|server|port|bucket|user|client_id|tenant|target_type|secure|vendor")

_NAMES = {
    "gmail_smtp": "Email (SMTP) password",
    "stripe": "Stripe secret key",
    "o365_sso": "Microsoft 365 client secret",
    "offsite_backup_policy": "Offsite storage (S3) keys",
    "gemini_ai": "Google Gemini key",
    "meta_ai": "Meta AI key",
    "google_cloud": "Google Cloud key",
    "print_mail": "Print-and-mail key",
}

_NOT_RECORDED = (
    "This backup does not say which passwords, keys or two-factor settings it left out. "
    "Check Email & Integrations, and have each administrator check two-factor sign-in"
)


def note_left_out(left_out: dict, table: str, row: dict) -> None:
    """Note by name what the archive will not hold of this row."""
    if table == "users" and row.get("totp_enabled"):
        left_out["two_factor"].append(row["username"])
    if table == "core_integrations":
        config = row.get("config") or {}
        names = [k for k, v in config.items() if SECRET_KEY_RE.search(k) and v]
        if row.get("api_key"):
            names.append("api_key")
        if names:
            left_out["integrations"][row["provider"]] = names


def _config(row: dict) -> dict:
    config = row.get("config")
    return config if isinstance(config, dict) else {}


def _destination(row: dict) -> tuple:
    settings = {
        k: str(v)
        for k, v in _config(row).items()
        if _DESTINATION_RE.search(k) and not SECRET_KEY_RE.search(k) and not k.startswith("external_") and v not in ("", None)
    }
    return str(row.get("project_id") or ""), settings


def _person(row: dict) -> tuple[str, str]:
    return str(row.get("username") or "").lower(), str(row.get("email") or "").lower()


class KeptSecrets:
    """What this server holds now, read before the restore empties its tables."""

    def __init__(self, conn: Conn, manifest: dict) -> None:
        noted = manifest.get("secrets_left_out")
        self._recorded = isinstance(noted, dict)
        self._noted: dict = noted if isinstance(noted, dict) else {}
        # As dicts, like the archived rows they are compared with.
        self._integrations = {
            r["provider"]: dict(r)
            for r in conn.execute("SELECT provider, api_key, project_id, config FROM core_integrations").fetchall()
        }
        self._webhooks = {
            r["target_url"]: r["secret"]
            for r in conn.execute("SELECT target_url, secret FROM outbound_webhooks WHERE secret <> ''").fetchall()
        }
        self._two_factor = {
            _person(dict(r)): dict(r)
            for r in conn.execute(
                "SELECT username, email, totp_secret, totp_last_step FROM users WHERE totp_enabled AND totp_secret <> ''"
            ).fetchall()
        }
        self._archived: set[str] = set()
        self.must_reenter: list[str] = [] if self._recorded else [_NOT_RECORDED]

    def fill(self, table: str, rows: list[dict]) -> None:
        """Put this server's secrets into the archived rows that came without them."""
        if table == "core_integrations":
            for row in rows:
                self._fill_integration(row)
        elif table == "outbound_webhooks":
            for row in rows:
                self._fill_webhook(row)
        elif table == "users":
            for row in rows:
                self._fill_two_factor(row)

    def _fill_integration(self, row: dict) -> None:
        provider = str(row.get("provider"))
        self._archived.add(provider)
        saved = self._integrations.get(provider)
        if saved:
            same = _destination(saved) == _destination(row)
            if same and not row.get("api_key"):
                row["api_key"] = saved["api_key"]
            config = _config(row)
            for name, value in _config(saved).items():
                if SECRET_KEY_RE.search(name) and value and not config.get(name) and (same or name in _NEVER_SENT):
                    row["config"] = config = {**config, name: value}
        self._list_missing(provider, row)

    def _list_missing(self, provider: str, row: dict) -> None:
        name = _NAMES.get(provider, provider)
        if self._recorded:
            noted = self._noted.get("integrations", {}).get(provider, [])
        else:
            noted = ["api_key"] if row.get("enabled") and provider in _NAMES else []
        for key in noted:
            if key == "api_key":
                missing, label = not row.get("api_key"), name
            else:
                missing = not _config(row).get(key)
                label = {
                    "webhook_secret": f"{name.split()[0]} webhook signing secret",
                    "archive_password": "Offsite backup archive password",
                }.get(key, name)
            if missing and label not in self.must_reenter:
                self.must_reenter.append(label)

    def _fill_webhook(self, row: dict) -> None:
        if not row.get("secret"):
            row["secret"] = self._webhooks.get(row.get("target_url"), "")
        if not row["secret"]:
            self.must_reenter.append(f"Signing secret of the webhook {row.get('name')}")

    def _fill_two_factor(self, row: dict) -> None:
        saved = self._two_factor.get(_person(row))
        if saved:
            row.update(totp_enabled=True, totp_secret=saved["totp_secret"], totp_last_step=saved["totp_last_step"])
        elif row.get("username") in self._noted.get("two_factor", []):
            self.must_reenter.append(f"Two-factor sign-in for {row['username']}")

    def finish(self) -> list[str]:
        """Everything to enter again, with the saved keys whose settings the archive does not have at all."""
        for provider, saved in self._integrations.items():
            if provider not in self._archived and saved["api_key"]:
                self.must_reenter.append(f"{_NAMES.get(provider, provider)} (this backup has no settings for it)")
        return self.must_reenter
