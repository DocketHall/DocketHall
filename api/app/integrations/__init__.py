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

"""Settings for outside providers (Google Cloud, email, print and mail) and notification routing."""
from fastapi import APIRouter

from ..messages.webhooks import router as _webhooks_router
from . import google_cloud, notification_routing, print_mail, smtp_settings
from ..credentials.key_masks import mask_key
from .schema import TABLES
from .smtp_settings import apply_server_mail_settings, load_email_state


router = APIRouter(prefix="/api/integrations", tags=["integrations"])
for _part in (google_cloud, smtp_settings, print_mail, notification_routing):
    router.include_router(_part.router)
router.include_router(_webhooks_router)

__all__ = ["TABLES", "apply_server_mail_settings", "load_email_state", "mask_key", "router"]
