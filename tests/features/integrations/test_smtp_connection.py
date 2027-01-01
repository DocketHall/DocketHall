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


"""Outgoing mail connects to the address that was checked, not to whatever the name says next."""

import itertools
import socket
import ssl

import pytest

PUBLIC, PRIVATE = "93.184.216.34", "10.0.0.5"


@pytest.fixture()
def network(monkeypatch):
    """A name that is public when it is checked and private from then on. Returns the addresses dialled."""
    answers = itertools.chain([PUBLIC], itertools.repeat(PRIVATE))
    dialled = []

    def connect(address, *_, **__):
        host = address[0]
        dialled.append(host if host[0].isdigit() else next(answers))
        ours, theirs = socket.socketpair()
        theirs.close()
        return ours

    monkeypatch.delenv("DEMO_MODE", raising=False)
    monkeypatch.delenv("ALLOW_PRIVATE_SMTP_HOST", raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_, **__: [(2, 1, 6, "", (next(answers), 0))])
    monkeypatch.setattr(socket, "create_connection", connect)
    return dialled


def send(port):
    from app.messages.mail_server import send_smtp_mail

    send_smtp_mail("smtp.example.org", port, "clerk@example.com", "pw", ["pat@example.com"], "Hi", "Hello")


@pytest.mark.parametrize("port", [587, 465])
def test_mail_goes_to_the_address_that_was_checked(network, monkeypatch, port):
    names = []

    def wrap(self, sock, *_, server_hostname=None, **__):
        names.append(server_hostname)
        return sock

    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", wrap)
    with pytest.raises(OSError):  # the stand-in server hangs up
        send(port)
    assert network == [PUBLIC]
    assert names == (["smtp.example.org"] if port == 465 else [])  # the certificate is checked against the name


def test_a_name_that_also_leads_inside_the_network_is_never_dialled(network, monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_, **__: [(2, 1, 6, "", (PUBLIC, 0)), (2, 1, 6, "", (PRIVATE, 0))])
    with pytest.raises(ValueError, match="private or internal"):
        send(587)
    assert not network


@pytest.mark.parametrize("subject", ["Request from Pat\r\nLee", "Request from Pat\nLee", "Request from Pat\u2028Lee"])
def test_a_line_break_in_a_subject_does_not_stop_the_message(network, monkeypatch, subject):
    from app.messages import mail_server

    sent = []

    class Server:
        def __init__(self, *_, **__): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def ehlo(self): pass
        def starttls(self, **_): pass
        def login(self, *_): pass
        def send_message(self, message): sent.append(message["Subject"])

    monkeypatch.setattr(mail_server, "_PinnedSMTP", Server)
    mail_server.send_smtp_mail("smtp.example.org", 587, "clerk@example.com", "pw", ["pat@example.com"], subject, "Hello")
    assert sent == ["Request from Pat Lee"]
