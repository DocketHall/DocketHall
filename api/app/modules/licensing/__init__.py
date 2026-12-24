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

"""Business & Contractor Licensing, Compliance Programs, and Recurring Renewals module.

Permits keep the contractors and programs, because a permit names its contractor and is checked against their license.
This module adds the screens, permissions and assistant tools, and uses the records through ``LicensingRecords``.
"""
from ...module_parts import PublicCard, PublicSite
from ...registry import CivicModule
from . import tools

MODULE = CivicModule(
    id="licensing",
    name="Licensing & Compliance",
    description="Contractor licenses, COI/bond tracking, rental & fire compliance inspections, and automated recurring renewals.",
    position=30,
    permissions=[
        {"key": "licensing.manage", "label": "Manage Contractors, Compliance Programs & Renewals"},
    ],
    features=[
        {"key": "contractors", "label": "Contractor Licensing & Registry", "description": "Track contractor licenses, insurance, and bond expirations.", "default": True, "routes": [r"^/api/permits/contractors(/|$)"]},
        {"key": "compliance_programs", "label": "Rental & Fire Compliance Programs", "description": "Recurring inspection cycles for rental properties and businesses.", "default": True, "routes": [r"^/api/permits/compliance-programs(/|$)"]},
    ],
    nav_groups=[
        {
            "id": "licensing-staff",
            "label": "Licensing & Compliance",
            "section_title": "Staff",
            "permission": "licensing.manage",
            "items": [
                {"section": "contractors", "label": "Contractors & Licenses", "permission": "licensing.manage", "feature": "contractors"},
                {"section": "compliance-programs", "label": "Rental & Fire Compliance", "permission": "licensing.manage", "feature": "compliance_programs"},
                {"section": "renewals", "label": "Recurring Renewals", "permission": "licensing.manage"},
                {"section": "license-fees", "label": "License & Other Fees", "permission": "licensing.manage", "icon": "pay"},
            ],
        },
        {
            "id": "licensing-resident",
            "label": "Licensing & Contractors",
            "section_title": "Applicant",
            "permission": "permits.submit",
            "items": [
                {"section": "my-account/contractor", "label": "Contractor Registration", "permission": "permits.submit", "feature": "contractors", "icon": "contractors"},
            ],
        },
    ],
    public=PublicSite(cards=(PublicCard("licensing"),)),
    assistant_tools=tools.TOOLS,
)
