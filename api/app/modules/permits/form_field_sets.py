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


VARIANCE_CUSTOM_FIELDS: list[dict[str, Any]] = [
    {
        "key": "legal_description",
        "section": "E. Legal Description",
        "label": "Legal Description of Property",
        "type": "textarea",
        "required": False,
        "help_text": "Lot, Block, Subdivision, or metes & bounds from deed/survey.",
    },
    {
        "key": "city_code_sections",
        "section": "G. Applicable City Code Sections",
        "label": "City Code Section(s) from which variance is requested",
        "type": "text",
        "required": True,
        "help_text": "List the specific zoning or city code section numbers (e.g., Section 302.040 Setbacks).",
    },
    {
        "key": "variance_request_details",
        "section": "H. Variance Request",
        "label": "State how you wish to vary from the City Code",
        "type": "textarea",
        "required": True,
        "help_text": "Describe exact dimensions, setbacks, height, or impervious surface relief requested.",
    },
    {
        "key": "practical_difficulties_unique",
        "section": "J. Variance Criteria",
        "label": "1. Are there practical difficulties or particular hardships due to unique circumstances of the property?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Explain why the lot shape, topography, wetlands, or existing conditions make compliance difficult.",
    },
    {
        "key": "strict_interpretation_hardship",
        "section": "J. Variance Criteria",
        "label": "2. Would strict interpretation of the Zoning Ordinance deprive the property of reasonable use?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Explain how the variance puts the property to use in a reasonable manner permitted by the ordinance.",
    },
    {
        "key": "not_self_created",
        "section": "J. Variance Criteria",
        "label": "3. Are the unique circumstances NOT created by the landowner?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Confirm the plight is due to circumstances unique to the property and not created by the owner.",
    },
    {
        "key": "no_special_privilege",
        "section": "J. Variance Criteria",
        "label": "4. Will granting the variance avoid conferring a special privilege denied to neighboring properties?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Economic considerations alone do not constitute practical difficulties.",
    },
    {
        "key": "essential_character_preserved",
        "section": "J. Variance Criteria",
        "label": "5. Is the variance in harmony with the Zoning Ordinance and will it preserve the essential character of the locality?",
        "type": "yes_no_explain",
        "required": True,
        "help_text": "Address neighborhood character, views, drainage, and public health/safety.",
    },
    {
        "key": "other_gov_permits",
        "section": "K. Other Governmental Permits",
        "label": "Are other governmental permits required (DNR, Watershed District, County, State)?",
        "type": "yes_no_explain",
        "required": False,
        "help_text": "If Yes, list the agency and permit status or attach copies.",
    },
    {
        "key": "exceeds_25_impervious",
        "section": "L. Impervious Surface",
        "label": "Does the proposed project exceed 25% total impervious surface on the lot?",
        "type": "yes_no_explain",
        "required": False,
        "help_text": "Explain mitigation or stormwater plan if exceeding 25%.",
    },
    {
        "key": "impervious_surface_table",
        "section": "L. Impervious Surface",
        "label": "Impervious Surface Breakdown (sq ft)",
        "type": "impervious_table",
        "required": False,
        "help_text": "Enter Existing, Proposed, and Change (sq ft) for each applicable surface.",
        "rows": [
            "Home Footprint",
            "Garage",
            "Deck / Porch / Patio",
            "Driveway / Parking",
            "Sidewalks / Walkways",
            "Shed / Accessory Structures",
            "Pool / Spa",
            "Retaining Walls / Other",
            "Total Impervious Surface (sq ft)",
            "Lot Area / % Impervious",
        ],
    },
]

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
