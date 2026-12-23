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

"""The former place of these functions, for code that still imports them from here."""
from .email_addresses import checked_email, validate_email_field, validate_optional_email
from .images import MAX_IMAGE_DIMENSION, MAX_IMAGE_PIXELS, detect_safe_image_type, strip_image_metadata

__all__ = [
    "MAX_IMAGE_DIMENSION",
    "MAX_IMAGE_PIXELS",
    "checked_email",
    "detect_safe_image_type",
    "strip_image_metadata",
    "validate_email_field",
    "validate_optional_email",
]
