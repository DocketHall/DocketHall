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

"""Optional veraPDF CLI integration for deep PDF/UA-1 structural validation."""
from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
from typing import Any

from ..child_process import run_limited
from ..env import settings as env_settings
from .typesetting import minimal_env

logger = logging.getLogger(__name__)

_MAX_VERAPDF_BYTES = 50 * 1024 * 1024
_MAX_ISSUES = 50
_VERAPDF_TIMEOUT_SECONDS = 30
_MAX_REPORT_BYTES = 20 * 1024 * 1024


def find_verapdf_binary() -> str | None:
    """Return path to the veraPDF CLI executable if installed, else None."""
    configured = env_settings.verapdf_bin.strip()
    if configured:
        return configured if os.path.isfile(configured) and os.access(configured, os.X_OK) else None
    return shutil.which("verapdf")


def parse_verapdf_json(raw_json: str) -> dict[str, Any]:
    """Parse veraPDF `--format json` output into a concise summary dict."""
    try:
        data = json.loads(raw_json or "{}")
    except (ValueError, TypeError):
        return {
            "available": True,
            "compliant": False,
            "profile": "PDF/UA-1",
            "failed_rules": 0,
            "failed_checks": 0,
            "issues": [{"rule": "parse_error", "description": "Unable to parse veraPDF JSON output"}],
        }

    jobs = ((data.get("report") or {}).get("jobs")) or []
    if not jobs:
        return {
            "available": True,
            "compliant": False,
            "profile": "PDF/UA-1",
            "failed_rules": 0,
            "failed_checks": 0,
            "issues": [{"rule": "no_job", "description": "veraPDF returned no validation job result"}],
        }

    vr = jobs[0].get("validationResult") or []
    res = vr[0] if isinstance(vr, list) and vr else (vr if isinstance(vr, dict) else {})
    details = res.get("details") or {}
    rule_summaries = details.get("ruleSummaries") or []

    issues: list[dict[str, Any]] = []
    for rs in rule_summaries:
        if not isinstance(rs, dict) or rs.get("status") != "failed":
            continue
        issues.append({
            "rule": f"{rs.get('specification', '')} {rs.get('clause', '')}.{rs.get('testNumber', '')}".strip(),
            "description": str(rs.get("description") or "").strip()[:300],
            "failed_checks": int(rs.get("failedChecks") or 0),
        })
        if len(issues) >= _MAX_ISSUES:
            break

    return {
        "available": True,
        "compliant": bool(res.get("compliant")),
        "profile": str(res.get("profileName") or "PDF/UA-1"),
        "failed_rules": int(details.get("failedRules") or len(issues)),
        "failed_checks": int(details.get("failedChecks") or 0),
        "issues": issues,
    }


def validate_pdf_with_verapdf(pdf_bytes: bytes, *, flavour: str = "ua1") -> dict[str, Any]:
    """Run veraPDF against pdf_bytes when installed; return structured availability notice otherwise."""
    if not pdf_bytes or len(pdf_bytes) > _MAX_VERAPDF_BYTES:
        return {
            "available": False,
            "compliant": None,
            "profile": "PDF/UA-1",
            "failed_rules": 0,
            "failed_checks": 0,
            "issues": [],
            "message": "PDF is empty or exceeds the 50 MB veraPDF validation limit.",
        }

    binary = find_verapdf_binary()
    if not binary:
        return {
            "available": False,
            "compliant": None,
            "profile": "PDF/UA-1",
            "failed_rules": 0,
            "failed_checks": 0,
            "issues": [],
            "message": (
                "veraPDF is not installed on this server. Install veraPDF or set VERAPDF_BIN "
                "for full PDF/UA-1 structure tree, reading order, and XMP validation."
            ),
        }

    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(pdf_bytes)
            tmp_path = tf.name
        safe_flavour = flavour if flavour in ("ua1", "ua2") else "ua1"
        proc = run_limited(
            [binary, "--flavour", safe_flavour, "--format", "json", tmp_path],
            seconds=_VERAPDF_TIMEOUT_SECONDS,
            most_bytes=_MAX_REPORT_BYTES,
            env=minimal_env("JAVA_HOME", "JAVA_OPTS"),
        )
        return parse_verapdf_json(proc.stdout.decode("utf-8", "replace"))
    except subprocess.TimeoutExpired:
        logger.warning("veraPDF validation timed out after %ss", _VERAPDF_TIMEOUT_SECONDS)
        return {
            "available": True,
            "compliant": False,
            "profile": "PDF/UA-1",
            "failed_rules": 0,
            "failed_checks": 0,
            "issues": [{"rule": "timeout", "description": "veraPDF validation timed out"}],
        }
    except Exception:
        logger.warning("veraPDF execution failed", exc_info=True)
        return {
            "available": False,
            "compliant": None,
            "profile": "PDF/UA-1",
            "failed_rules": 0,
            "failed_checks": 0,
            "issues": [],
            "message": "veraPDF execution failed.",
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                os.unlink(tmp_path)
