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

"""Checking an S3 address before the server connects to it."""
import ipaddress
import socket
from urllib.parse import urlparse
from ..env import settings as env_settings
from ..other_sites import external_search


def _as_ip(value) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """The address a string names, an IPv4 one for a mapped IPv6 one, or None when it is not an address."""
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return ip.ipv4_mapped
    return ip


def _is_local(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified


def _private_endpoint_host(endpoint: str) -> str:
    """The host of an endpoint that may be on a private network, but not on this machine or the metadata service."""
    parsed = urlparse(endpoint if "://" in endpoint else f"https://{endpoint}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("S3 endpoint must not contain embedded credentials")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain", "metadata.google.internal") or host.endswith(".localhost"):
        raise ValueError("S3 endpoint cannot target localhost or metadata hosts")
    return host


def _resolve_private_host(host: str) -> str | None:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve S3 endpoint host: {host}") from exc
    pinned_ip: str | None = None
    for info in infos:
        ip = _as_ip(info[4][0])
        if ip is None:
            continue
        if _is_local(ip):
            raise ValueError("S3 endpoint resolves to a loopback or link-local IP")
        if pinned_ip is None:
            pinned_ip = str(ip)
    return pinned_ip


def _private_endpoint_ip(endpoint: str) -> str | None:
    host = _private_endpoint_host(endpoint)
    ip = _as_ip(host)
    if ip is None:
        return _resolve_private_host(host)
    if _is_local(ip):
        raise ValueError("S3 endpoint cannot target loopback or link-local IPs")
    return str(ip)


def resolve_s3_endpoint_target(raw_endpoint: str, *, require_https: bool = False) -> tuple[str, str | None]:
    s3_ep = (raw_endpoint or "").strip()
    if not s3_ep:
        return "", None
    if env_settings.allow_private_s3_endpoint:
        return s3_ep, _private_endpoint_ip(s3_ep)
    if require_https and s3_ep.lower().startswith("http://"):
        raise ValueError("Public S3 endpoints must use HTTPS (set ALLOW_PRIVATE_S3_ENDPOINT=true for local HTTP)")
    url = s3_ep if "://" in s3_ep else f"https://{s3_ep}"
    _, pinned_ip = external_search.resolve_public_url(url, resolve_dns=True)
    return s3_ep, pinned_ip
