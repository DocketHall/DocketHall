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

export const DEFAULT_WORKFLOW_STEPS = [
  { step_name: 'Staff Review & Approval', department: 'Permits', assigned_to: '' },
];
