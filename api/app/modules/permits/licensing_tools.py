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


"""What the assistant can do with contractors and compliance programs. The work is in ``licensing_handlers.py``."""

from ...values.dates import in_words
from ...registry.module_parts import AssistantTool
from ...registry.tool_helpers import rest_action
from . import licensing_handlers as handlers

TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="add_contractor_license",
        description="Add a contractor license record. It counts as non-compliant until an insurance expiry date or a certificate is recorded.",
        action=rest_action("add_contractor_license", handlers.add_contractor_license_tool),
        permissions=("licensing.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "business_name": {"type": "STRING", "description": "Contractor business name"},
                "license_number": {"type": "STRING", "description": "License number"},
                "license_type": {"type": "STRING", "description": "e.g. 'General Contractor', 'Plumbing', 'Mechanical', 'Electrical'"},
                "email": {"type": "STRING", "description": "Contact email"},
                "phone": {"type": "STRING", "description": "Contact phone"},
                "insurance_expires_at": {"type": "STRING", "description": "Liability insurance expiry YYYY-MM-DD, only if the user gave it"},
            },
            "required": ["business_name", "license_number"],
        },
        features=("contractors",),
        also_needs=("permits", "permits.manage"),
        title=lambda a: f"Add contractor license '{a.get('business_name', '')}' ({a.get('license_number', '')})"
        + (f", insured until {in_words(a['insurance_expires_at'])}" if a.get("insurance_expires_at") else ""),
        defaults={"license_type": "General Contractor"},
    ),
    AssistantTool(
        name="list_contractor_licenses",
        description="List or search licensed contractors.",
        handler=handlers.list_contractor_licenses_tool,
        permissions=("licensing.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional business name or license number"},
                "status": {"type": "STRING", "description": "Optional status filter"},
            },
        },
        changes_data=False,
        features=("contractors",),
        also_needs=("permits", "permits.manage"),
    ),
    AssistantTool(
        name="list_compliance_programs",
        description="List or search Rental & Fire Recurring Compliance Programs by property address, owner, parcel ID, certificate number, or program type.",
        handler=handlers.list_compliance_programs_tool,
        permissions=("licensing.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional property address, owner name, parcel ID, or certificate number"},
                "program_type": {"type": "STRING", "description": "Optional program type (e.g. 'Rental Housing', 'Fire Inspection')"},
                "status": {"type": "STRING", "description": "Optional status ('active', 'inactive', 'suspended')"},
            },
        },
        changes_data=False,
        features=("compliance_programs",),
        also_needs=("permits", "permits.manage"),
    ),
    AssistantTool(
        name="update_contractor_license",
        description="Update a contractor license (status, email, phone, license_type).",
        action=rest_action("update_contractor_license", handlers.update_contractor_license_tool),
        permissions=("licensing.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "contractor_id": {"type": "INTEGER", "description": "Contractor ID"},
                "license_number": {"type": "STRING", "description": "License number if contractor_id is unknown"},
                "status": {"type": "STRING", "description": "Status: 'active', 'suspended', 'expired', or 'revoked'"},
                "email": {"type": "STRING", "description": "Updated email"},
                "phone": {"type": "STRING", "description": "Updated phone"},
            },
        },
        features=("contractors",),
        also_needs=("permits", "permits.manage"),
        title=lambda a: f"Update contractor license {a.get('license_number') or '#' + str(a.get('contractor_id', ''))}",
    ),
    AssistantTool(
        name="create_compliance_program",
        description="Register a recurring compliance inspection program (e.g. Rental, Fire, Health).",
        action=rest_action("create_compliance_program", handlers.create_compliance_program_tool),
        permissions=("licensing.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "program_type": {"type": "STRING", "description": "Program type (e.g. 'Rental Housing', 'Fire Safety', 'Health')"},
                "property_address": {"type": "STRING", "description": "Property address"},
                "owner_name": {"type": "STRING", "description": "Owner name"},
                "cycle_months": {"type": "INTEGER", "description": "Inspection cycle in months (default 12)"},
                "next_inspection_date": {"type": "STRING", "description": "Next inspection YYYY-MM-DD"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["program_type", "property_address"],
        },
        features=("compliance_programs",),
        also_needs=("permits", "permits.manage"),
        open_in_demo=True,
        title=lambda a: f"Create {a.get('program_type', 'compliance')} program at {a.get('property_address', '')}",
        defaults={"cycle_months": 12},
    ),
    AssistantTool(
        name="record_compliance_inspection",
        description="Record an inspection outcome on a recurring compliance program.",
        action=rest_action("record_compliance_inspection", handlers.record_compliance_inspection_tool),
        permissions=("licensing.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "program_id": {"type": "INTEGER", "description": "Compliance program ID"},
                "result": {"type": "STRING", "description": "Result: 'pass' or 'fail'"},
                "inspector": {"type": "STRING", "description": "Inspector name"},
                "notes": {"type": "STRING", "description": "Inspection notes. Required with 'fail': what must be corrected; the agent is emailed it"},
            },
            "required": ["program_id", "result"],
        },
        features=("compliance_programs",),
        also_needs=("permits", "permits.manage"),
        open_in_demo=True,
        title=lambda a: f"Record {a.get('result', '')} inspection on compliance program #{a.get('program_id', '')}",
    ),
]
