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

"""Municipal Codification module: recursive City Code tree, revisions, OCR/PDF/URL/ZIP bulk import, & reader."""
"""Municipal Codification package."""
from .bulk_import import router as bulk_router
from .bulk_workers import router as bulk_workers_router
from .routes import router
from .schema import bootstrap
from .url_discovery import (
    _is_safe_public_http_url,
    _unpack_pdf_zip,
    extract_pdf_links_from_html,
    router as url_discovery_router,
)

router.include_router(url_discovery_router)
router.include_router(bulk_router)
router.include_router(bulk_workers_router)

__all__ = [
    "_is_safe_public_http_url",
    "_unpack_pdf_zip",
    "bootstrap",
    "extract_pdf_links_from_html",
    "router",
]
