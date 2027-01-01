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

import type { CustomField } from '../detailTypes.js';

export const PERMIT_ADMIN_TABS = ['catalog', 'portal', 'notifications'];

export const STANDARD_TIERED_BRACKETS = [
  { max_valuation: 500, base_fee: 29.5, excess_over: 0, rate_per_unit: 0, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 2000, base_fee: 23.5, excess_over: 500, rate_per_unit: 3.05, unit_size: 100, round_up_fraction: true },
  { max_valuation: 25000, base_fee: 69.25, excess_over: 2000, rate_per_unit: 14.0, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 50000, base_fee: 391.25, excess_over: 25000, rate_per_unit: 10.1, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 100000, base_fee: 643.75, excess_over: 50000, rate_per_unit: 7.0, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 500000, base_fee: 993.75, excess_over: 100000, rate_per_unit: 5.6, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 1000000, base_fee: 3233.75, excess_over: 500000, rate_per_unit: 4.75, unit_size: 1000, round_up_fraction: true },
  { max_valuation: null, base_fee: 5608.75, excess_over: 1000000, rate_per_unit: 3.15, unit_size: 1000, round_up_fraction: true },
];

export const PERMIT_FIELD_OPTIONS = [
  ['applicant_email', 'Email'],
  ['applicant_phone', 'Phone'],
  ['property_address', 'Address / Location'],
  ['building_name', 'Building / Zone'],
  ['suite_name', 'Suite / Rack #'],
  ['parcel_id', 'Parcel #'],
  ['owner_name', 'Owner'],
  ['contractor_name', 'Contractor'],
  ['contractor_license', 'License #'],
  ['estimated_value', 'Est. Value'],
  ['project_description', 'Description'],
];

export const PERMIT_NOTIFICATION_EVENTS = [
  {
    key: 'permits_submitted',
    label: 'New Permit Application Submitted',
    description: 'Sent when an applicant or staff member submits a new permit application or renewal.',
  },
  {
    key: 'permits_updated',
    label: 'Permit Status or Details Updated',
    description: 'Sent when a permit status, reviewer assignment, application details, or review notes are updated.',
  },
  {
    key: 'permits_documents',
    label: 'Documentation Added or Updated',
    description: 'Sent when plans or supporting documents are uploaded, superseded, or removed from a permit.',
  },
  {
    key: 'permits_activity',
    label: 'Inspections, Workflow & Messages',
    description: 'Sent when workflow steps, inspections, messages, or fee ledger entries are added or updated.',
  },
];

export const VARIANCE_TEMPLATE_FIELDS: CustomField[] = [
  { key: 'legal_description', section: 'E. Legal Description', label: 'Legal Description of Property', type: 'textarea', required: false, help_text: 'Lot, Block, Subdivision, or metes & bounds from deed/survey.' },
  { key: 'city_code_sections', section: 'G. Applicable City Code Sections', label: 'City Code sections from which variance is requested', type: 'text', required: true, help_text: 'List the specific zoning or city code section numbers.' },
  { key: 'variance_request_details', section: 'H. Variance Request', label: 'State how you wish to vary from the City Code', type: 'textarea', required: true, help_text: 'Describe exact dimensions, setbacks, height, or impervious surface relief requested.' },
  { key: 'practical_difficulties_unique', section: 'J. Variance Criteria', label: '1. Are there practical difficulties or particular hardships due to unique circumstances of the property?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'strict_interpretation_hardship', section: 'J. Variance Criteria', label: '2. Would strict interpretation of the Zoning Ordinance deprive the property of reasonable use?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'not_self_created', section: 'J. Variance Criteria', label: '3. Are the unique circumstances NOT created by the landowner?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'no_special_privilege', section: 'J. Variance Criteria', label: '4. Will granting the variance avoid conferring a special privilege denied to neighboring properties?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'essential_character_preserved', section: 'J. Variance Criteria', label: '5. Is the variance in harmony with the Zoning Ordinance and will it preserve the essential character of the locality?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'other_gov_permits', section: 'K. Other Governmental Permits', label: 'Are other governmental permits required (DNR, Watershed District, County, State)?', type: 'yes_no_explain', required: false, help_text: '' },
  { key: 'exceeds_25_impervious', section: 'L. Impervious Surface', label: 'Does the proposed project exceed 25% total impervious surface on the lot?', type: 'yes_no_explain', required: false, help_text: '' },
  { key: 'impervious_surface_table', section: 'L. Impervious Surface', label: 'Impervious Surface Breakdown (sq ft)', type: 'impervious_table', required: false, help_text: '', rows: ['Home Footprint', 'Garage', 'Deck / Porch / Patio', 'Driveway / Parking', 'Sidewalks / Walkways', 'Shed / Accessory Structures', 'Pool / Spa', 'Retaining Walls / Other', 'Total Impervious Surface (sq ft)', 'Lot Area / % Impervious'] },
];

export const DEFAULT_WORKFLOW_STEPS = [
  { step_name: 'Staff Review & Approval', department: 'Permits', assigned_to: '' },
];
