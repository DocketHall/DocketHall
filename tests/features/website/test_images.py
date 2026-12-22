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

"""Images."""

from __future__ import annotations

import asyncio
import io
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app import blog_utils
from app.blog import routes as blog_routes
from fastapi import HTTPException


class ImagesTests(unittest.TestCase):
    def test_strip_image_metadata_removes_jpeg_exif(self) -> None:
        from app.blog_utils import strip_image_metadata
        from PIL import Image

        img = Image.new("RGB", (16, 16), color=(10, 80, 160))
        exif = img.getexif()
        exif[271] = "SecretPhoneMake"  # Make
        exif[305] = "InternalCameraApp"  # Software
        buf = io.BytesIO()
        img.save(buf, format="JPEG", exif=exif.tobytes())
        raw_with_exif = buf.getvalue()
        self.assertIn(b"SecretPhoneMake", raw_with_exif)

        cleaned = strip_image_metadata(raw_with_exif, "jpg")
        self.assertNotIn(b"SecretPhoneMake", cleaned)
        self.assertNotIn(b"InternalCameraApp", cleaned)
        with Image.open(io.BytesIO(cleaned)) as out_img:
            self.assertEqual(len(out_img.getexif()), 0)

    def test_strip_image_metadata_strict_rejects_corrupt_and_runs_in_threadpool(self):
        with self.assertRaises(ValueError):
            blog_utils.strip_image_metadata(b"\x89PNG\r\n\x1a\ncorrupt-payload", "png", strict=True)

        fake_file = MagicMock(filename="bad.png")
        fake_file.read = AsyncMock(return_value=b"\x89PNG\r\n\x1a\ncorrupt-payload")
        with (
            patch.object(blog_routes, "run_in_threadpool", side_effect=ValueError("Invalid or unsupported image file")) as tp_mock,
            self.assertRaises(HTTPException) as ctx,
        ):
            asyncio.run(blog_routes._upload_validated_image(fake_file, "blog/posts/1"))
        self.assertEqual(ctx.exception.status_code, 400)
        tp_mock.assert_called_once()
