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

"""Backup archives encrypted with a password that the city keeps outside this server.

The file is a header (mark, salt, nonce prefix) followed by pieces of the archive, each sealed with AES-256-GCM.
A piece's nonce holds its number and whether it is the last, so none can be moved, left out or cut off.
"""

import os
import tempfile
from collections.abc import Iterator
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from ..credentials.crypto import decrypt_secret
from ..db.rows import Conn

SUFFIX = ".enc"
_MARK = b"DOCKETHALL-ENCRYPTED-BACKUP-1\n"
_SALT, _PREFIX, _TAG = 16, 7, 16
_PIECE = 1024 * 1024


class CannotDecrypt(ValueError):
    """The password is wrong, or the file is damaged. The two cannot be told apart."""


def _cipher(password: str, salt: bytes) -> AESGCM:
    return AESGCM(Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(password.encode("utf-8")))


def _nonce(prefix: bytes, number: int, last: bool) -> bytes:
    return prefix + number.to_bytes(4, "big") + bytes([last])


def _pieces(source: BinaryIO, size: int) -> Iterator[tuple[int, bytes, bool]]:
    """(number, bytes, whether it is the last). There is always at least one."""
    number, piece = 0, source.read(size)
    while True:
        following = source.read(size)
        yield number, piece, not following
        if not following:
            return
        number, piece = number + 1, following


def _beside(path: str, suffix: str) -> str:
    handle, name = tempfile.mkstemp(prefix="dockethall-backup-", suffix=suffix, dir=os.path.dirname(path))
    os.close(handle)
    return name


def encrypt_file(path: str, password: str) -> str:
    """Write an encrypted copy beside this file and return its path."""
    salt, prefix = os.urandom(_SALT), os.urandom(_PREFIX)
    header = _MARK + salt + prefix
    cipher = _cipher(password, salt)
    result = _beside(path, SUFFIX)
    try:
        with open(path, "rb") as source, open(result, "wb") as out:
            out.write(header)
            for number, piece, last in _pieces(source, _PIECE):
                out.write(cipher.encrypt(_nonce(prefix, number, last), piece, header))
    except BaseException:
        os.unlink(result)
        raise
    return result


def is_encrypted(path: str) -> bool:
    with open(path, "rb") as source:
        return source.read(len(_MARK)) == _MARK


def decrypt_file(path: str, password: str) -> str:
    """Write the readable archive beside this file and return its path. Raises CannotDecrypt."""
    result = _beside(path, ".zip")
    try:
        with open(path, "rb") as source, open(result, "wb") as out:
            header = source.read(len(_MARK) + _SALT + _PREFIX)
            salt, prefix = header[len(_MARK):-_PREFIX], header[-_PREFIX:]
            if len(salt) != _SALT:
                raise CannotDecrypt
            cipher = _cipher(password, salt)
            for number, piece, last in _pieces(source, _PIECE + _TAG):
                out.write(cipher.decrypt(_nonce(prefix, number, last), piece, header))
    except (InvalidTag, CannotDecrypt):
        os.unlink(result)
        raise CannotDecrypt("Wrong archive password, or the file is damaged") from None
    except BaseException:
        os.unlink(result)
        raise
    return result


def saved_password(conn: Conn) -> str:
    """The password this city's offsite backups are encrypted with, or ''."""
    row = conn.execute(
        "SELECT config->>'archive_password' AS password FROM core_integrations WHERE provider = 'offsite_backup_policy'"
    ).fetchone()
    return decrypt_secret(row["password"]) if row else ""
