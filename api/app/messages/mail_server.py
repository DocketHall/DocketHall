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

"""The saved mail server settings, and delivering one message over SMTP."""
import ipaddress
import smtplib
import socket
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from ..env import settings as env_settings
from ..other_sites import external_search
from ..credentials.crypto import decrypt_secret
from ..auth import config as auth_config
from ..db.rows import Conn

def get_smtp_config(conn: Conn) -> tuple[str, int, str, str, str] | None:
    row = conn.execute(
        "SELECT enabled, api_key, project_id, config "
        "FROM core_integrations WHERE provider = 'gmail_smtp'"
    ).fetchone()
    if not row or not row["enabled"]:
        return None
    app_pw = decrypt_secret((row["api_key"] or "").strip())
    sender = (row["project_id"] or "").strip()
    cfg = row["config"] if isinstance(row["config"], dict) else {}
    if not sender or not app_pw:
        return None
    smtp_host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
    smtp_port = int(cfg.get("smtp_port") or 587)
    smtp_user = (cfg.get("smtp_username") or "").strip()
    return smtp_host, smtp_port, sender, app_pw, smtp_user


def _checked_smtp_ip(address: str, allow_private: bool) -> str:
    """The address, refused when mail must not be sent to it. Raises ValueError also for what is not an address."""
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    local = ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified
    if allow_private:
        if local:
            raise ValueError("SMTP host cannot target loopback or link-local IPs")
    elif local or ip.is_private or ip.is_reserved:
        raise ValueError("SMTP host cannot target private or internal IP addresses")
    return str(ip)


def _smtp_host_name(raw_host: str) -> tuple[str, str]:
    """The host as typed, and as it is looked up."""
    host = (raw_host or "").strip()
    if not host:
        host = "smtp.gmail.com"
    if "://" in host or "/" in host or any(c.isspace() for c in host):
        raise ValueError("Invalid SMTP host format")
    low = host.lower().strip("[]")
    if low in ("localhost", "localhost.localdomain", "metadata.google.internal") or low.endswith(".localhost"):
        raise ValueError("SMTP host cannot target localhost or metadata hosts")
    return host, low


def _is_ip_address(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _resolved_smtp_ip(name: str, allow_private: bool) -> str:
    """The first address of a name, once every address of it has been checked."""
    try:
        infos = socket.getaddrinfo(name, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("SMTP host could not be resolved") from exc
    if not infos:
        raise ValueError("SMTP host could not be resolved")
    pinned_ip: str | None = None
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            checked = _checked_smtp_ip(str(sockaddr[0]), allow_private)
            if pinned_ip is None:
                pinned_ip = checked
    if pinned_ip is None:
        raise ValueError("SMTP host could not be resolved")
    return pinned_ip


def _resolve_smtp_target(raw_host: str, *, resolve_dns: bool = True) -> tuple[str, str | None]:
    host, low = _smtp_host_name(raw_host)
    allow_private = env_settings.allow_private_smtp_host
    if not allow_private:
        external_search.validate_public_url(f"https://{host}", resolve_dns=False)
    if _is_ip_address(low):
        return host, _checked_smtp_ip(low, allow_private)
    if not resolve_dns:
        return host, None
    return host, _resolved_smtp_ip(low, allow_private)


def validate_smtp_host(raw_host: str, *, resolve_dns: bool = True) -> str:
    host, _ = _resolve_smtp_target(raw_host, resolve_dns=resolve_dns)
    return host


class _PinnedSMTP(smtplib.SMTP):
    """SMTP client that connects directly to a pre-validated IP while preserving TLS SNI/hostname."""

    def __init__(self, host: str, port: int, pinned_ip: str, timeout: float = 15):
        self._pinned_ip = pinned_ip
        super().__init__(host=host, port=port, timeout=timeout)

    def _get_socket(self, _host, port, timeout):
        return socket.create_connection((self._pinned_ip, port), timeout, self.source_address)


class _PinnedSMTP_SSL(smtplib.SMTP_SSL):
    """SMTP_SSL client that connects directly to a pre-validated IP while preserving TLS SNI/hostname."""

    _host: str  # set by SMTP_SSL; missing from its type stubs

    def __init__(self, host: str, port: int, pinned_ip: str, timeout: float = 15, context=None):
        self._pinned_ip = pinned_ip
        super().__init__(host=host, port=port, timeout=timeout, context=context)

    def _get_socket(self, _host, port, timeout):
        new_socket = socket.create_connection((self._pinned_ip, port), timeout, self.source_address)
        return self.context.wrap_socket(new_socket, server_hostname=self._host)


def send_smtp_mail(
    smtp_host: str,
    smtp_port: int,
    sender_email: str,
    app_password: str,
    to_emails: list[str],
    subject: str,
    body: str,
    *,
    html_body: str = "",
    sender_name: str = "",
    smtp_username: str = "",
    extra_headers: dict[str, str] | None = None,
) -> None:
    if auth_config.is_demo_mode():
        return
    smtp_host, pinned_ip = _resolve_smtp_target(smtp_host, resolve_dns=True)
    msg = EmailMessage()
    clean_sender_name = " ".join(sender_name.split())
    msg["From"] = formataddr((clean_sender_name, sender_email)) if clean_sender_name else sender_email
    msg["To"] = ", ".join(to_emails)
    msg["Subject"] = " ".join(subject.split())  # a header is one line; names in it may hold line breaks
    for name, value in (extra_headers or {}).items():
        msg[name] = value
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    login_user = (smtp_username or "").strip() or sender_email
    port_num = int(smtp_port)
    tls_ctx = ssl.create_default_context()
    if port_num == 465:
        with _PinnedSMTP_SSL(smtp_host, port_num, pinned_ip or smtp_host, timeout=15, context=tls_ctx) as smtp:
            smtp.login(login_user, app_password)
            smtp.send_message(msg)
    else:
        with _PinnedSMTP(smtp_host, port_num, pinned_ip or smtp_host, timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls(context=tls_ctx)
            smtp.ehlo()
            smtp.login(login_user, app_password)
            smtp.send_message(msg)
