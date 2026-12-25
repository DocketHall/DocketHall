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

"""Authenticator-app codes (TOTP) and their setup link."""
import base64
import hashlib
import hmac
import logging
import struct
from datetime import UTC, datetime
from urllib.parse import quote

_logger = logging.getLogger(__name__)

def _totp_code(secret_b32: str, counter: int) -> str:
    padded = secret_b32.strip().upper()
    padded += "=" * ((8 - len(padded) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{code_int % 1_000_000:06d}"


def verify_totp_step(secret_b32: str, code: str, *, min_step: int = 0, window: int = 1) -> int | None:
    clean = (code or "").strip().replace(" ", "")
    # isdigit() alone allows other alphabets' digits, which compare_digest cannot take.
    if not secret_b32 or len(clean) != 6 or not (clean.isascii() and clean.isdigit()):
        return None
    step = int(datetime.now(UTC).timestamp()) // 30
    for delta in range(-window, window + 1):
        cand_step = step + delta
        if cand_step > min_step and hmac.compare_digest(_totp_code(secret_b32, cand_step), clean):
            return cand_step
    return None


def build_otpauth_uri(secret_b32: str, username: str, issuer: str = "DocketHall") -> str:
    label = quote(f"{issuer}:{username}", safe=":")
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(issuer)}&digits=6&period=30"


def qr_svg(text: str) -> str:
    """Render `text` as an SVG QR code, or "" when it cannot be drawn (the key can still be typed)."""
    try:
        # Imported here: slow to load.
        from reportlab.graphics import renderSVG
        from reportlab.graphics.barcode import qr
        from reportlab.graphics.shapes import Drawing

        widget = qr.QrCodeWidget(text)
        x0, y0, x1, y1 = widget.getBounds()
        size = 180.0
        drawing = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
        drawing.add(widget)
        svg = renderSVG.drawToString(drawing)
        return svg.decode("utf-8") if isinstance(svg, bytes) else svg
    except Exception:
        _logger.warning("Could not render the authenticator QR code", exc_info=True)
        return ""
