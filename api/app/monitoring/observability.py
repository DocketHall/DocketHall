# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Structured JSON logging, readiness checks, and rate-limited error alerting."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC
import json
import logging
import threading
import time
import urllib.request
from ..env import settings as env_settings
from ..other_sites import http_client

_ALERT_LOCK = threading.Lock()
_ALERT_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="obs-alert")
_LAST_ALERT_AT: dict[tuple[str, str], float] = {}
_ALERT_COOLDOWN_SEC = 60.0
_MAX_ALERT_KEYS = 1000


class JsonLogFormatter(logging.Formatter):
    """Format log records as single-line JSON for log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for attr in ("request_id", "tenant", "method", "path", "status_code", "duration_ms"):
            val = getattr(record, attr, None)
            if val is not None:
                payload[attr] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_structured_logging() -> None:
    """Enable JSON structured logging on the root logger when LOG_FORMAT=json."""
    fmt = env_settings.log_format.strip().lower()
    if fmt != "json":
        return
    root = logging.getLogger()
    for handler in root.handlers:
        handler.setFormatter(JsonLogFormatter())
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        root.addHandler(handler)


class _WithoutQuery(logging.Filter):
    """Drops what follows the ? from the web server's log lines, because links in emails carry one-time tokens there."""

    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn logs (client, method, address, HTTP version, status).
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, address, *rest = record.args
            record.args = (client, method, str(address).split("?", 1)[0], *rest)
        return True


def keep_queries_out_of_access_log() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _WithoutQuery) for f in access.filters):
        access.addFilter(_WithoutQuery())


def send_error_alert(exc_type: str, path: str = "", request_id: str = "") -> None:
    """Send a rate-limited webhook alert on unhandled 500 errors if ERROR_ALERT_WEBHOOK_URL is set."""
    webhook_url = env_settings.error_alert_webhook_url.strip()
    is_prod = (
        env_settings.environment.strip().lower() == "production"
        or env_settings.managed_hosting
        or env_settings.cookie_secure is True
    )
    allowed_schemes = ("https://",) if is_prod else ("http://", "https://")
    if not webhook_url or not webhook_url.lower().startswith(allowed_schemes):
        return
    now = time.monotonic()
    key = (exc_type, path)
    with _ALERT_LOCK:
        last = _LAST_ALERT_AT.get(key)
        if last is not None and now - last < _ALERT_COOLDOWN_SEC:
            return
        if key not in _LAST_ALERT_AT and len(_LAST_ALERT_AT) >= _MAX_ALERT_KEYS:
            expired = [k for k, ts in _LAST_ALERT_AT.items() if now - ts >= _ALERT_COOLDOWN_SEC]
            for k in expired:
                del _LAST_ALERT_AT[k]
            if len(_LAST_ALERT_AT) >= _MAX_ALERT_KEYS:
                oldest = sorted(_LAST_ALERT_AT.items(), key=lambda kv: kv[1])[: len(_LAST_ALERT_AT) - _MAX_ALERT_KEYS + 1]
                for k, _ in oldest:
                    del _LAST_ALERT_AT[k]
        _LAST_ALERT_AT[key] = now

    body = json.dumps({
        "service": "dockethall-api",
        "timestamp": datetime.now(UTC).isoformat(),
        "request_id": request_id,
        "path": path,
        "error_type": exc_type,
        "summary": f"Unhandled {exc_type or 'error'} on {path or 'unknown path'}",
    }).encode("utf-8")

    def _post() -> None:
        try:
            req = urllib.request.Request(
                webhook_url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with http_client.public_urlopen(http_client.ALERT, req):
                pass
        except Exception as exc:
            logging.getLogger(__name__).warning("Could not send the error alert (%s)", type(exc).__name__)

    _ALERT_EXECUTOR.submit(_post)


def check_readiness(pool, get_storage_fn, get_bucket_fn) -> tuple[bool, dict]:
    """Verify PostgreSQL and object storage connectivity for /api/ready."""
    checks: dict[str, dict] = {}
    all_ok = True
    log = logging.getLogger(__name__)

    try:
        with pool.connection() as conn:
            conn.execute("SELECT 1").fetchone()
        checks["database"] = {"ok": True}
    except Exception:
        all_ok = False
        log.warning("Readiness database check failed", exc_info=True)
        checks["database"] = {"ok": False}

    try:
        st = get_storage_fn()
        bkt = get_bucket_fn()
        # Normally made when the first file is stored, so a new site does not have it yet.
        if not st.bucket_exists(bkt):
            st.make_bucket(bkt)
        exists = bool(st.bucket_exists(bkt))
        checks["storage"] = {"ok": exists}
        if not exists:
            all_ok = False
    except Exception:
        all_ok = False
        log.warning("Readiness storage check failed", exc_info=True)
        checks["storage"] = {"ok": False}

    return all_ok, checks
