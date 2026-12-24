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

"""Forms and opinion polls that a city makes for its residents."""
from ....email_addresses import normalize_forward_emails, parse_and_validate_forward_emails
from .forwarding import send_waiting_answers
from .models import FormIn, FormPatch, FormSubmitIn
from .questions import clean_fields
from .routes import router
from .submissions import form_submission_items

__all__ = [
    "FormIn",
    "FormPatch",
    "FormSubmitIn",
    "clean_fields",
    "form_submission_items",
    "normalize_forward_emails",
    "parse_and_validate_forward_emails",
    "router",
    "send_waiting_answers",
]
