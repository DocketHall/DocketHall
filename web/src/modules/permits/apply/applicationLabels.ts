/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

export type Labels = ReturnType<typeof applicationLabels>;

/** What the form calls each answer. The answers page repeats these words. */
export function applicationLabels(isAnnualLicense: boolean) {
  return {
    permit_type_id: 'Permit Type',
    permit_use_id: 'Permit Application / Use',
    applicant_name: 'Applicant Full Name',
    applicant_email: 'Email',
    applicant_phone: 'Phone',
    property_address: isAnnualLicense ? 'Location / Rack / Resident Address' : 'Land Address',
    building_name: isAnnualLicense ? 'Beach / Zone' : 'Building Name',
    suite_name: isAnnualLicense ? 'Rack / Slot / Tag #' : 'Suite / Unit ID',
    parcel_id: 'Parcel Number',
    owner_name: 'Owner Name',
    contractor_name: 'Contractor Name',
    contractor_license: 'Contractor State License #',
    estimated_value: 'Estimated Project Value',
    project_name: 'Project Name',
    prerequisite_permit_id: 'Prerequisite / Enabling Permit',
    project_description: isAnnualLicense ? 'Vessel / Item Details (make, color, length, notes)' : 'Project Description / Scope of Work',
  };
}

export function certification(forSomeoneElse: boolean) {
  return forSomeoneElse
    ? 'The applicant has certified that the information and documents provided are accurate and that all contractors hold valid licenses.'
    : 'I certify that the information and documents provided are accurate and that all contractors hold valid licenses.';
}
