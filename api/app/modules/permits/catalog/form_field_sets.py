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

"""Ready-made custom fields for particular kinds of application."""

from typing import Any


VACANT_BUILDING_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "vacancy_start_date",
        "section": "Vacancy Details",
        "label": "Date Building Became Vacant",
        "type": "date",
        "required": True,
    },
    {
        "key": "vacancy_reason",
        "section": "Vacancy Details",
        "label": "Reason for Vacancy & Expected Duration",
        "type": "textarea",
        "required": True,
    },
    {
        "key": "maintenance_contact",
        "section": "Emergency & Maintenance Contact",
        "label": "Local Caretaker / Property Manager (Name, Address & 24-Hr Phone)",
        "type": "text",
        "required": True,
    },
    {
        "key": "utilities_secured",
        "section": "Property Security & Safety",
        "label": "Are all doors/windows secured and utilities safely maintained or shut off?",
        "type": "yes_no_explain",
        "required": True,
    },
]

HOME_OCCUPANCY_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "business_name",
        "section": "Home Occupation Details",
        "label": "Business / Trade Name",
        "type": "text",
        "required": True,
    },
    {
        "key": "business_description",
        "section": "Home Occupation Details",
        "label": "Describe the nature of the home occupation and activities conducted on-site",
        "type": "textarea",
        "required": True,
    },
    {
        "key": "floor_area_pct",
        "section": "Zoning Compliance Checklist",
        "label": "Percentage of dwelling floor area used for the home occupation (%)",
        "type": "number",
        "required": True,
    },
    {
        "key": "nonresident_employees",
        "section": "Zoning Compliance Checklist",
        "label": "Will any non-resident employees work on the premises?",
        "type": "yes_no_explain",
        "required": True,
    },
    {
        "key": "customer_traffic",
        "section": "Zoning Compliance Checklist",
        "label": "Expected customer/client visits or deliveries per week & off-street parking available",
        "type": "textarea",
        "required": True,
    },
    {
        "key": "exterior_signage_storage",
        "section": "Zoning Compliance Checklist",
        "label": "Any exterior signage, outdoor storage, noise, or equipment visible from neighboring properties?",
        "type": "yes_no_explain",
        "required": True,
    },
]

ESCROW_REFUND_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "original_permit_number",
        "section": "Escrow & Permit Reference",
        "label": "Original Permit / Application Number",
        "type": "text",
        "required": True,
    },
    {
        "key": "escrow_amount",
        "section": "Escrow & Permit Reference",
        "label": "Escrow Deposit Amount ($)",
        "type": "number",
        "required": True,
    },
    {
        "key": "completion_date",
        "section": "Escrow & Permit Reference",
        "label": "Project Completion / Final Inspection Date",
        "type": "date",
        "required": True,
    },
    {
        "key": "payee_name_address",
        "section": "Refund Payee",
        "label": "Payee Name & Mailing Address for Refund Check",
        "type": "textarea",
        "required": True,
    },
]

ROW_FRANCHISEE_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "company_name",
        "section": "Franchisee Registration",
        "label": "Franchisee / Utility Company Legal Name",
        "type": "text",
        "required": True,
    },
    {
        "key": "franchise_authority",
        "section": "Franchisee Registration",
        "label": "Franchise Ordinance / Statutory Authority",
        "type": "text",
        "required": False,
    },
    {
        "key": "emergency_contact",
        "section": "24/7 Operations Contact",
        "label": "24-Hour Emergency Dispatch Contact (Name & Phone)",
        "type": "text",
        "required": True,
    },
    {
        "key": "facilities_scope",
        "section": "24/7 Operations Contact",
        "label": "Summary of facilities or work planned in City Right-of-Way",
        "type": "textarea",
        "required": False,
    },
]
