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

"""The bodies of complaint, work order and asset requests."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from ...email_addresses import validate_email_field
from ...money import require_one_amount
from ...phone_numbers import validate_phone_field
from .schema import DEFAULT_HEARING_BODY, DEFAULT_HEARING_DAYS, DEFAULT_ORDINANCE_PRESETS, check_finite_coord


class ComplaintSettingsIn(BaseModel):
    code_citation: str = Field(default="", max_length=200)
    privacy_statute: str = Field(default="", max_length=200)
    max_compliance_days: int = 60
    hearing_body: str = Field(default=DEFAULT_HEARING_BODY, max_length=200)
    hearing_request_days: int = Field(default=DEFAULT_HEARING_DAYS, ge=1, le=365)
    hearing_instructions: str = Field(default="", max_length=2000)
    ordinance_presets: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: list(DEFAULT_ORDINANCE_PRESETS), max_length=200)


class ComplaintCreateIn(BaseModel):
    intake_channel: str = Field(default="written", max_length=32)
    is_anonymous: bool = False
    is_real_property_complaint: bool = True
    complainant_name: str = Field(default="", max_length=200)
    complainant_email: str = Field(default="", max_length=254)
    complainant_phone: str = Field(default="", max_length=40)
    complainant_address: str = Field(default="", max_length=300)
    subject_property_address: str = Field(default="", max_length=300)
    subject_person_name: str = Field(default="", max_length=200)
    ordinance_section: str = Field(default="", max_length=200)
    conduct_description: str = Field(..., max_length=5000)
    date_observed: str = Field(default="", max_length=64)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)

    _validate_email = field_validator("complainant_email")(validate_email_field)
    _validate_phone = field_validator("complainant_phone")(validate_phone_field)

    _check_finite_coord = field_validator("latitude", "longitude")(check_finite_coord)


class ComplaintPatchIn(BaseModel):
    status: str | None = Field(default=None, max_length=32)
    assigned_to: str | None = Field(default=None, max_length=120)
    assisting_agency: str | None = Field(default=None, max_length=200)
    investigation_report: str | None = Field(default=None, max_length=20000)
    internal_notes: str | None = Field(default=None, max_length=20000)
    ordinance_section: str | None = Field(default=None, max_length=200)
    subject_property_address: str | None = Field(default=None, max_length=300)
    subject_person_name: str | None = Field(default=None, max_length=200)
    council_meeting_date: str | None = Field(default=None, max_length=64)
    final_resolution: str | None = Field(default=None, max_length=10000)
    hearing_requested: bool | None = None
    code_section_id: int | None = None
    enforcement_stage: str | None = Field(default=None, max_length=64)
    reinspection_date: str | None = Field(default=None, max_length=64)
    citation_amount: str | None = Field(default=None, max_length=64)
    # Only for a notice issued without one.
    nov_observed_violation: str | None = Field(default=None, max_length=5000)


class ReinspectionIn(BaseModel):
    inspect_date: str = Field(default="", max_length=64)
    inspector: str = Field(default="", max_length=120)
    outcome: str = Field(default="scheduled", max_length=64)
    notes: str = Field(default="", max_length=5000)
    resolve_if_compliant: bool = False


class ComplaintDocumentPatch(BaseModel):
    is_confidential: bool


class NoticeOfViolationIn(BaseModel):
    issuing_official: str = Field(..., max_length=200)
    violation_datetime: str = Field(..., max_length=64)  # YYYY-MM-DD, or YYYY-MM-DDTHH:MM when the time is known
    observed_violation: str = Field(..., max_length=5000)  # what the city found, never the words of the complainant
    required_action: str = Field(..., max_length=5000)
    compliance_deadline: str = Field(..., max_length=64)  # YYYY-MM-DD, <= 60 days from today per Section 618.040


class ComplaintMessageIn(BaseModel):
    body: str = Field(..., max_length=5000)
    is_internal: bool = False


class WorkOrderIn(BaseModel):
    category: str = Field(default="Pothole / Street", max_length=120)
    asset_id: str = Field(default="", max_length=120)
    asset_record_id: int | None = None
    location: str = Field(default="", max_length=300)
    description: str = Field(..., max_length=5000)
    priority: str = Field(default="normal", max_length=32)
    assigned_crew: str = Field(default="", max_length=200)
    estimated_cost: str = Field(default="", max_length=64)
    reporter_name: str = Field(default="", max_length=200)
    reporter_email: str = Field(default="", max_length=254)
    source_complaint_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)

    _validate_email = field_validator("reporter_email")(validate_email_field)

    _check_finite_coord = field_validator("latitude", "longitude")(check_finite_coord)

    _one_cost = field_validator("estimated_cost")(require_one_amount)


class WorkOrderPatch(BaseModel):
    status: str | None = Field(default=None, max_length=32)
    priority: str | None = Field(default=None, max_length=32)
    assigned_crew: str | None = Field(default=None, max_length=200)
    asset_id: str | None = Field(default=None, max_length=120)
    asset_record_id: int | None = None
    estimated_cost: str | None = Field(default=None, max_length=64)
    completion_notes: str | None = Field(default=None, max_length=5000)

    _one_cost = field_validator("estimated_cost")(require_one_amount)


class PublicWorkOrderIn(BaseModel):
    category: str = Field(default="Pothole / Street", max_length=120)
    location: str = Field(default="", max_length=300)
    description: str = Field(..., max_length=5000)
    reporter_name: str = Field(default="", max_length=200)
    reporter_email: str = Field(default="", max_length=254)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)

    _validate_email = field_validator("reporter_email")(validate_email_field)

    _check_finite_coord = field_validator("latitude", "longitude")(check_finite_coord)


class AssetIn(BaseModel):
    asset_tag: str = Field("", max_length=60)
    name: str = Field(..., min_length=1, max_length=200)
    category: str = Field("Streets & Sidewalks", max_length=100)
    location: str = Field("", max_length=240)
    status: Literal["operational", "needs_maintenance", "out_of_service", "retired"] = "operational"
    condition: Literal["excellent", "good", "fair", "poor", "critical"] = "good"
    manufacturer: str = Field("", max_length=160)
    model_serial: str = Field("", max_length=160)
    installed_date: str = Field(default="", max_length=64)
    warranty_expires: str = Field(default="", max_length=64)
    maintenance_interval_days: int = Field(0, ge=0, le=3650)
    last_maintained_at: str = Field(default="", max_length=64)
    notes: str = Field("", max_length=2000)


class AssetPatch(BaseModel):
    asset_tag: str | None = Field(None, max_length=60)
    name: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=100)
    location: str | None = Field(None, max_length=240)
    status: Literal["operational", "needs_maintenance", "out_of_service", "retired"] | None = None
    condition: Literal["excellent", "good", "fair", "poor", "critical"] | None = None
    manufacturer: str | None = Field(None, max_length=160)
    model_serial: str | None = Field(None, max_length=160)
    installed_date: str | None = Field(default=None, max_length=64)
    warranty_expires: str | None = Field(default=None, max_length=64)
    maintenance_interval_days: int | None = Field(None, ge=0, le=3650)
    last_maintained_at: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(None, max_length=2000)
