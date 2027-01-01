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

"""Encryption."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.credentials import crypto as crypto_mod
from cryptography.fernet import Fernet


class EncryptionTests(unittest.TestCase):
    def test_crypto_multifernet_encryption_and_rotation(self) -> None:
        k1 = Fernet.generate_key().decode()
        k2 = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"SECRETS_ENCRYPTION_KEY": k1}, clear=False):
            token = crypto_mod.encrypt_secret("sk_live_test_123")
            self.assertTrue(token.startswith("enc:v1:"))
            self.assertEqual(crypto_mod.decrypt_secret(token), "sk_live_test_123")
        with patch.dict(os.environ, {"SECRETS_ENCRYPTION_KEY": f"{k2},{k1}"}, clear=False):
            self.assertEqual(crypto_mod.decrypt_secret(token), "sk_live_test_123")

    def test_a_password_typed_as_encrypted_text_is_encrypted_again(self) -> None:
        with patch.dict(os.environ, {"SECRETS_ENCRYPTION_KEY": Fernet.generate_key().decode()}, clear=False):
            of_another_city = crypto_mod.encrypt_secret("their-password")
            self.assertEqual(crypto_mod.decrypt_secret(crypto_mod.encrypt_secret(of_another_city)), of_another_city)

    def test_a_stored_secret_that_is_not_encrypted_is_reported_and_not_used(self) -> None:
        with self.assertLogs("app.credentials.crypto", "WARNING") as log:
            self.assertEqual(crypto_mod.decrypt_secret("plain-key"), "")
        self.assertIn("not encrypted", log.output[0])
        self.assertNotIn("plain-key", log.output[0])
