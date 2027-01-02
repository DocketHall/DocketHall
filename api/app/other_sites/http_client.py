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

"""HTTP requests to outside services: one time limit and retry policy for each.

Only a GET or HEAD is ever tried again, and only when the connection failed or a gateway answered
502, 503 or 504. A timeout is not retried: someone may be waiting on the answer. A POST is sent once,
because the service may have acted on it; the outbox does its own retrying.

``public_urlopen`` is for addresses a person configured and applies the SSRF rules in
``external_search``. ``vendor_urlopen`` is for fixed vendor hosts; ``scripts/security_guard.py``
lists the modules that may use it.
"""
from collections.abc import Callable
from dataclasses import dataclass
import logging
import time
from typing import Any
import urllib.error
import urllib.request

from . import external_search

logger = logging.getLogger(__name__)

_RETRY_STATUSES = frozenset({502, 503, 504})
_RETRY_METHODS = frozenset({"GET", "HEAD"})
_RETRY_WAIT_SECONDS = 0.5


@dataclass(frozen=True)
class Service:
    name: str
    timeout: float
    retries: int = 1


MICROSOFT = Service("Microsoft", 10)
GITHUB = Service("GitHub", 6)
GOOGLE = Service("Google", 10)
AI = Service("AI provider", 60)
CODE_SOURCE = Service("municipal code source", 10)
SMS = Service("text message service", 8, retries=0)
WEBHOOK = Service("webhook", 5, retries=0)
ALERT = Service("error alert webhook", 5, retries=0)
LINK_CHECK = Service("website that a page links to", 8, retries=0)
PRINT_MAIL = Service("print-and-mail service", 20, retries=0)


def _method(request: urllib.request.Request | str) -> str:
    return "GET" if isinstance(request, str) else request.get_method().upper()


def _is_passing_failure(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in _RETRY_STATUSES
    if isinstance(exc, urllib.error.URLError):
        return not isinstance(exc.reason, TimeoutError)
    return isinstance(exc, ConnectionError)


def _send(service: Service, request: urllib.request.Request | str, call: Callable[[], Any]) -> Any:
    retries = service.retries if _method(request) in _RETRY_METHODS else 0
    for attempt in range(retries):
        try:
            return call()
        except (urllib.error.URLError, ConnectionError) as exc:
            if not _is_passing_failure(exc):
                raise
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
            # The exception may quote a proxy or address, so only its type is logged.
            logger.warning("%s did not answer (%s), attempt %s", service.name, type(exc).__name__, attempt + 1)
            time.sleep(_RETRY_WAIT_SECONDS)
    return call()


def vendor_urlopen(service: Service, request: urllib.request.Request | str, *, timeout: float | None = None) -> Any:
    """Open a request to a fixed vendor host."""
    limit = service.timeout if timeout is None else timeout
    return _send(service, request, lambda: urllib.request.urlopen(request, timeout=limit))


def public_urlopen(
    service: Service,
    request: urllib.request.Request,
    *,
    max_redirects: int = 0,
    timeout: float | None = None,
) -> Any:
    """Open a request to an address someone configured, checked and pinned on every attempt."""
    limit = service.timeout if timeout is None else timeout
    return _send(
        service,
        request,
        lambda: external_search.ssrf_safe_urlopen(request, timeout=limit, max_redirects=max_redirects),
    )
