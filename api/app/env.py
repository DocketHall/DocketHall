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

"""Every setting read from the environment. Imports nothing from the app.

``settings.<name>`` reads the variable each time it is used, so a module-level constant holds the
value from import and everything else follows the environment as it changes. ``settings.validate()``
runs at startup. ``docs/SELF_HOSTING.md`` holds ``settings_table()``; a test compares the two.
"""
from collections.abc import Callable
import hmac
import logging
import os
from typing import Any, overload
from urllib.parse import urlparse

_YES = ("1", "true", "yes")
_NO = ("0", "false", "no")


class SettingError(ValueError):
    """A setting holds a value that cannot be used."""


class Setting[T]:
    """One environment variable: its default, how it is read and what it may hold."""

    def __init__(
        self,
        default: str | None,
        help: str,
        parse: Callable[[str | None], T],
        allowed: str = "",
        blank_ok: bool = True,
        secret: bool = False,
    ) -> None:
        self.default, self.help, self.parse = default, help, parse
        self.allowed, self.blank_ok, self.secret = allowed, blank_ok, secret
        self.name = ""

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name.upper()

    @overload
    def __get__(self, obj: None, owner: type) -> "Setting[T]": ...
    @overload
    def __get__(self, obj: object, owner: type) -> T: ...
    def __get__(self, obj: object | None, owner: type) -> "Setting[T] | T":
        if obj is None:
            return self
        if self.secret:
            return self.parse(read_env_or_file(self.name))
        raw = os.environ.get(self.name, self.default)
        try:
            return self.parse(raw)
        except ValueError:
            raise SettingError(f"{self.name} must be {self.allowed}, not {raw!r}") from None

    def check(self) -> None:
        """Raise SettingError if the value set in the environment cannot be used."""
        raw = os.environ.get(self.name)
        if raw is None or (self.blank_ok and not raw.strip()):
            return
        try:
            self.parse(raw)
        except ValueError:
            raise SettingError(f"{self.name} must be {self.allowed}, not {raw!r}") from None
        words = _WORDS.get(self.allowed)
        if words and raw.strip().lower() not in words:
            raise SettingError(f"{self.name} must be {self.allowed}, not {raw!r}")


_FLAG = "true or false (1/0 and yes/no also work)"
_ONLY_TRUE = "true or false"
_WORDS = {_FLAG: _YES + _NO, _ONLY_TRUE: ("true", "false")}


def _text(default: str, help: str) -> Setting[str]:
    return Setting(default, help, lambda raw: raw or "")


def _optional(help: str) -> Setting[str | None]:
    """Unset is told apart from empty."""
    return Setting(None, help, lambda raw: raw)


def _secret(help: str) -> Setting[str]:
    """Read from ``NAME_FILE`` when that names a file with something in it, else from ``NAME``."""
    return Setting("", help, lambda raw: raw or "", secret=True)


def _number(default: int, help: str, *, blank_ok: bool = False) -> Setting[int]:
    return Setting(str(default), help, lambda raw: int(raw or ""), "a whole number", blank_ok)


def _decimal(default: int, help: str) -> Setting[float]:
    return Setting(str(default), help, lambda raw: float(raw or ""), "a number", False)


def _flag(help: str) -> Setting[bool]:
    """True for 1, true or yes."""
    return Setting("", help, lambda raw: (raw or "").strip().lower() in _YES, _FLAG)


def _only_true(help: str) -> Setting[bool]:
    """True for the word true alone."""
    return Setting("false", help, lambda raw: (raw or "").strip().lower() == "true", _ONLY_TRUE)


def _tri_state(help: str, allowed: str = _FLAG) -> Setting[bool | None]:
    """None when unset or empty, so the code can choose."""

    def parse(raw: str | None) -> bool | None:
        value = (raw or "").strip().lower()
        yes, no = (_YES, _NO) if allowed == _FLAG else (("true",), ("false",))
        return True if value in yes else False if value in no else None

    return Setting("", help, parse, allowed)


def _is_web_address(address: str) -> bool:
    parsed = urlparse(address)
    return parsed.scheme in ("http", "https") and bool(parsed.hostname) and not (parsed.query or parsed.fragment)


class Settings:
    """The variables the API reads, by name in lower case."""

    # Addresses and hosting
    app_base_url = _text("", "Public address, such as `https://portal.example.gov`: every link in an email or PDF starts with it. Required with `ENVIRONMENT=production` or `MANAGED_HOSTING`")
    cookie_secure = _tri_state("Send cookies over HTTPS only. Unset follows `APP_BASE_URL`")
    trusted_proxies = _text("", "Proxies whose forwarded client address is believed")
    environment = _text("", "`production` turns on stricter checks")
    managed_hosting = _flag("The host manages email, storage and API keys")
    demo_mode = _flag("Public demo: changes to infrastructure and outgoing messages are blocked")

    # Cities
    multi_tenant = _only_true("Serve several cities from one stack")
    tenant_base_domain = _text("", "Domain whose subdomains name a city")
    allow_tenant_header = _only_true("Accept the `X-Tenant-Slug` header. For testing only")
    city_timezone = _text("", "Time zone for a city that has not chosen one")
    enabled_modules = _optional("Comma-separated modules a new city starts with. Unset means all but those that start off, such as Spending Approvals")
    enable_experimental_features = _flag("Show and allow enabling experimental features on the Modules screen. For testing only")
    seed_sample_code = _only_true("Load a sample municipal code into the library of a new city")
    default_fee_schedule_url = _text("", "Fee schedule link a new permit portal starts with")
    default_fee_schedule_label = _text("", "Text of that link")

    # Sign-in and keys
    session_secret = _secret("Signs sessions and links")
    session_ttl_hours = _number(8, "Hours a session lasts without use")
    session_max_hours = _number(24, "Hours after which a session ends however often it is used")
    secrets_encryption_key = _secret("Encrypts saved passwords and API keys")
    allow_dev_encryption_key = _flag("Allow the built-in, public encryption key when no key is set. For development and demonstrations only")
    admin_initial_password = _secret("First password of the `admin` account of the server's first city")
    allow_default_admin_password = _flag("Allow the built-in first password. For development only")
    platform_admin_token = _secret("Token for the platform administration API")
    platform_support_username = _secret("Name of the platform-support account")
    platform_support_password = _secret("Password of the platform-support account")
    platform_support_totp_secret = _secret("Base32 authenticator key for platform support. Required with `MANAGED_HOSTING`")

    # Database
    postgres_host = _text("db", "Database server")
    postgres_port = _text("5432", "Database port")
    postgres_db = _text("dockethall", "Database name")
    postgres_user = _text("dockethall", "Database administrator login")
    postgres_password = _secret("Password of that login")
    postgres_use_app_role = Setting(
        "true", "Work as the restricted `dockethall_app` login. `false` uses the administrator login for everything",
        lambda raw: (raw or "").strip().lower() not in _NO, _FLAG,
    )
    db_pool_min_size = _number(1, "Fewest database connections kept open")
    db_pool_max_size = _number(10, "Most database connections open at once")
    db_pool_timeout = _decimal(10, "Seconds to wait for a free connection")
    db_statement_timeout_ms = _number(30000, "Longest a database statement may run")

    # Files and storage
    storage_backend = _text("s3", "`s3` or `local`")
    s3_endpoint = _text("", "Object storage server; `seaweedfs:8333` when empty")
    s3_bucket = _optional("Bucket for stored files; `records` when unset")
    s3_region = _text("us-east-1", "Object storage region")
    s3_secure = _only_true("Use HTTPS to reach object storage")
    s3_use_iam_role = _flag("Use the server's cloud role instead of keys")
    s3_access_key = _secret("Object storage access key")
    s3_secret_key = _secret("Object storage secret key")
    local_records_dir = _optional("Folder for stored files with `local` storage; `/data/records` when unset")
    backup_spool_dir = _text("", "Folder where backups are built")
    tmpdir = _text("", "Folder for uploads in progress")
    allow_private_s3_endpoint = _flag("Allow an off-site backup server on a private address")

    # Email, text messages and webhooks
    smtp_sender_email = _text("", "Address email is sent from; with a password, sets up email at startup")
    smtp_password = _secret("Mail server password")
    smtp_username = _text("", "Mail server user, if not the sender address")
    smtp_host = _text("smtp.gmail.com", "Mail server")
    smtp_port = _number(587, "Mail server port", blank_ok=True)
    allow_private_smtp_host = _flag("Allow a mail server on a private address")
    sms_webhook_url = _text("", "Where text messages are posted")
    allow_insecure_http_webhooks = _flag("Allow webhooks over plain HTTP")
    print_mail_webhook_secret = _secret("Verifies status reports from the print-and-mail service")
    error_alert_webhook_url = _text("", "Where server errors are reported")

    # Background work and limits
    daily_digest_enabled = _tri_state("Run daily and scheduled jobs. Unset means yes", _ONLY_TRUE)
    outbox_dispatch_enabled = _tri_state("Send waiting messages. Unset means yes", _ONLY_TRUE)
    api_replicas = _number(1, "Number of API containers", blank_ok=True)
    rate_limit_enabled = _tri_state("Limit repeated requests. Unset means yes. Failed sign-ins, and wrong guesses at the public lookups of bills, complaints, work orders and records requests, are always limited")
    shared_rate_limit = _tri_state("Keep limits in the database. Unset means yes with two or more replicas")
    log_format = _text("", "`json` for one JSON object per line")
    max_repo_file_bytes = _number(50 * 1024 * 1024, "Largest file in the document repository")
    max_permit_doc_bytes = _number(50 * 1024 * 1024, "Largest permit document")
    max_docs_per_permit = _number(50, "Most documents on one permit")
    max_links_per_permit = _number(25, "Most links on one permit")
    max_inspections_per_permit = _number(25, "Most inspections on one permit")
    max_messages_per_permit = _number(100, "Most messages on one permit")
    max_permit_drafts_per_user = _number(20, "Most unfinished applications for one person")
    max_active_permits_per_user = _number(50, "Most open permits for one person")
    max_code_pdf_bytes = _number(50 * 1024 * 1024, "Largest municipal code PDF")
    max_codification_zip_files = _number(250, "Most files in a code import archive")
    max_codification_zip_bytes = _number(250 * 1024 * 1024, "Largest unpacked size of that archive")
    codification_allowed_pdf_hosts = _text("", "Extra hosts code PDFs may be fetched from")
    max_ocr_pages = _number(60, "Most pages read by text recognition")
    max_ocr_seconds = _decimal(120, "Longest one text recognition may run")
    ocr_slot_wait_seconds = _decimal(30, "Longest to wait for text recognition to be free")
    verapdf_bin = _text("", "Path to the veraPDF checker")

    # AI
    gemini_api_key = _secret("Google Gemini key")
    gemini_model = _text("", "Gemini model, when none is saved in the app")
    meta_api_key = _secret("Meta AI key")
    meta_ai_api_key = _secret("Another name for `META_API_KEY`")
    meta_ai_api_url = _text("", "Address of the Meta AI service; its public API when empty")
    ai_daily_spend_limit_usd = _text("", "Most to spend on AI in a day, in US dollars")

    # Updates
    dockethall_upgrade_dir = _text("/upgrade", "Folder shared with the host updater")
    dockethall_github_repo = _text("DocketHall/DocketHall", "Repository checked for updates")
    dockethall_commit = _text("unknown", "Commit the image was built from; set by the build")
    dockethall_test_pg = _text("", "Set to 1 by the test suite; relaxes several safety checks")

    @staticmethod
    def declared() -> "list[Setting[Any]]":
        return [value for value in vars(Settings).values() if isinstance(value, Setting)]

    def validate(self) -> None:
        """Check every setting, and report all that are wrong at once."""
        problems = []
        for setting in self.declared():
            try:
                setting.check()
            except SettingError as exc:
                problems.append(str(exc))
        address = self.app_base_url.strip()
        if address and not _is_web_address(address):
            problems.append(f"APP_BASE_URL={address!r}: use the full public address, such as https://portal.example.gov")
        if not address:
            missing = "APP_BASE_URL is not set, so emails go out without links and password resets cannot be sent"
            if self.managed_hosting or self.environment.strip().lower() in ("production", "prod"):
                problems.append(missing)
            else:
                logging.getLogger(__name__).error("%s. Set it to the public address of this site.", missing)
        if problems:
            raise SettingError("Invalid settings:\n  " + "\n  ".join(problems))


settings = Settings()


def settings_table() -> str:
    """The settings as the Markdown table in docs/SELF_HOSTING.md."""
    rows = ["| Variable | Default | Description |", "| --- | --- | --- |"]
    for setting in Settings.declared():
        default = f"`{setting.default}`" if setting.default else "*(empty)*" if setting.default == "" else "*(unset)*"
        note = f". Or `{setting.name}_FILE`" if setting.secret else ""
        rows.append(f"| `{setting.name}` | {default} | {setting.help}{note} |")
    return "\n".join(rows)


def is_managed_hosting() -> bool:
    """Return True when infrastructure (SMTP, S3, Gemini, Google Cloud) is managed by the host."""
    return settings.managed_hosting


def read_env_or_file(name: str) -> str:
    file_path = os.environ.get(f"{name}_FILE", "").strip()
    if file_path and os.path.isfile(file_path):
        try:
            with open(file_path, encoding="utf-8") as fh:
                val = fh.read().strip()
                if val:
                    return val
        except OSError:
            # An unreadable secret file falls back to the variable; the value is never logged.
            logging.getLogger(__name__).warning("Could not read %s_FILE", name, exc_info=True)
    return os.environ.get(name, "").strip()


def constant_time_equal(a: str, b: str) -> bool:
    """compare_digest() raises on non-ASCII str, so always compare encoded bytes."""
    return hmac.compare_digest(a.encode("utf-8", "surrogatepass"), b.encode("utf-8", "surrogatepass"))
