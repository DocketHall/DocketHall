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
from .. import external_search


def resolve_s3_endpoint_target(raw_endpoint: str, *, require_https: bool = False) -> tuple[str, str | None]:  # noqa: C901, PLR0912
    s3_ep = (raw_endpoint or "").strip()
    if not s3_ep:
        return "", None
    allow_private = env_settings.allow_private_s3_endpoint
    if allow_private:
        ep_parsed = urlparse(s3_ep if "://" in s3_ep else f"https://{s3_ep}")
        if ep_parsed.username is not None or ep_parsed.password is not None:
            raise ValueError("S3 endpoint must not contain embedded credentials")
        ep_host = (ep_parsed.hostname or "").strip().lower()
        if not ep_host or ep_host in ("localhost", "localhost.localdomain", "metadata.google.internal") or ep_host.endswith(".localhost"):
            raise ValueError("S3 endpoint cannot target localhost or metadata hosts")
        pinned_ip: str | None = None
        try:
            ip = ipaddress.ip_address(ep_host)
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
                ip = ip.ipv4_mapped
            if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
                raise ValueError("S3 endpoint cannot target loopback or link-local IPs")
            pinned_ip = str(ip)
        except ValueError as exc:
            if "cannot target" in str(exc):
                raise
            try:
                infos = socket.getaddrinfo(ep_host, None, type=socket.SOCK_STREAM)
            except OSError as exc:
                raise ValueError(f"Could not resolve S3 endpoint host: {ep_host}") from exc
            for info in infos:
                try:
                    rip = ipaddress.ip_address(info[4][0])
                    if isinstance(rip, ipaddress.IPv6Address) and rip.ipv4_mapped:
                        rip = rip.ipv4_mapped
                    if rip.is_loopback or rip.is_link_local or rip.is_multicast or rip.is_unspecified:
                        raise ValueError("S3 endpoint resolves to a loopback or link-local IP")
                    if pinned_ip is None:
                        pinned_ip = str(rip)
                except ValueError as iexc:
                    if "resolves to" in str(iexc):
                        raise
                    continue
        return s3_ep, pinned_ip
    if require_https and s3_ep.lower().startswith("http://"):
        raise ValueError("Public S3 endpoints must use HTTPS (set ALLOW_PRIVATE_S3_ENDPOINT=true for local HTTP)")
    orig_ep = s3_ep
    if "://" not in s3_ep:
        s3_ep = f"https://{s3_ep}"
    _, pinned_ip = external_search.resolve_public_url(s3_ep, resolve_dns=True)
    return orig_ep, pinned_ip
