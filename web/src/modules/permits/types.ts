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

/**
 * Shapes of the permit data the API sends, and of the forms built from it. Ones that other features come to
 * read belong in core/types.ts.
 */

import type { PermitPayload } from '../../core/types.js';

export interface WorkflowStep {
  id: number;
  status: string;
  step_name?: string;
  assigned_to?: string | null;
  department?: string | null;
  notes?: string | null;
}

/** A review step still being waited on, as outstandingReviewTags describes it. */
export interface ReviewTag {
  id: number;
  label: string;
  stepName?: string;
  assignedTo?: string | null;
}

export interface PermitFeeSummary {
  fees_assessed_cents?: number;
  payments_cents?: number;
  balance_due_cents?: number;
  escrow_due_cents?: number;
}

/** A permit as the review queue and the permit screens read it. */
export interface PermitRecord extends PermitPayload {
  permit_type_name?: string;
  permit_use_name?: string | null;
  permit_kind?: string;
  applicant_name?: string;
  parcel_id?: string | null;
  assigned_to?: string | null;
  expires_at?: string | null;
  created_at?: string | null;
  review_notes?: string | null;
  missing_documents?: string[];
  workflow_steps?: WorkflowStep[];
  fee_summary?: PermitFeeSummary | null;
  statutory_clock?: { started?: boolean | string | null } | null;
}

export interface ScheduledInspection {
  id: number;
  permit_id: number;
  permit_number: string;
  property_address?: string | null;
  inspection_type: string;
  inspector?: string | null;
  scheduled_date?: string | null;
  requested_window?: string | null;
  checklist?: { status?: string }[] | null;
}

/** A permit type, as the catalog sends it. */
export interface CatalogType {
  id: number;
  name?: string | null;
  description?: string | null;
  kind?: string;
  pricing_mode?: string;
  base_fee_cents?: number | null;
  state_surcharge_cents?: number;
  required_fields?: string[];
  comes_with_purchase?: boolean;
}

/** One use of a permit type, as the catalog sends it. */
export interface CatalogUse {
  id: number;
  permit_type_id: number;
  name?: string | null;
  description?: string | null;
  fee_amount?: string | null;
  upfront_fee_cents?: number | null;
  escrow_cents?: number;
}

export interface PortalSettings {
  general_instructions?: string | null;
  required_documents_note?: string | null;
  fee_schedule_url?: string | null;
  fee_schedule_label?: string | null;
  payment_instructions?: string | null;
  payment_url?: string | null;
}

export interface PublicCatalog {
  settings: PortalSettings;
  types: CatalogType[];
  uses: CatalogUse[];
}

export interface Parcel {
  id: number;
  parcel_id: string;
  address?: string | null;
  building_name?: string | null;
  suite_name?: string | null;
  owner_name?: string | null;
  zoning_district?: string | null;
  latitude?: number | null;
  longitude?: number | null;
}

/** What the property page itself reads of a profile; its cards read the rest. */
export interface PropertyProfile {
  parcel?: Parcel | null;
}

/** The parcel form of the property page. `original` is the saved parcel being changed, if there is one. */
export interface EditingParcel {
  parcel_id: string;
  address: string;
  owner_name: string;
  lot: string;
  block: string;
  section: string;
  zoning_district: string;
  building_name: string;
  suite_name: string;
  notes: string;
  original?: Parcel | null;
}

/** The new-parcel form: every input holds text. */
export interface ParcelDraft {
  parcel_id: string;
  address: string;
  building_name: string;
  suite_name: string;
  owner_name: string;
  zoning_district: string;
  latitude: string;
  longitude: string;
}

export interface ComplianceProgram {
  id: number;
  program_type: string;
  property_address: string;
  parcel_id?: string | null;
  unit_count: number;
  owner_name?: string | null;
  local_agent_name?: string | null;
  local_agent_phone?: string | null;
  local_agent_email?: string | null;
  cycle_months: number;
  last_inspected_date?: string;
  next_inspection_date?: string;
  last_result: string;
  inspector?: string | null;
  certificate_number?: string | null;
  status: string;
  notes?: string | null;
  due_status: string;
  days_until_due: number | null;
  certificate_override_at?: string | null;
}

/** The compliance program form. Its numbers are text while they are being typed. */
export interface ComplianceForm {
  program_type: string;
  property_address: string;
  parcel_id: string;
  unit_count: number | string;
  owner_name: string;
  local_agent_name: string;
  local_agent_phone: string;
  local_agent_email: string;
  cycle_months: number | string;
  last_inspected_date: string;
  next_inspection_date: string;
  last_result: string;
  inspector: string;
  certificate_number: string;
  status: string;
  notes: string;
}

/** The signed-in user's own contractor registration. */
export interface ContractorRegistration {
  id: number;
  status: string;
  license_number: string;
  business_name: string;
  license_type?: string | null;
  contact_name?: string | null;
  email?: string | null;
  phone?: string | null;
  address?: string | null;
  license_expires_at?: string;
  insurance_carrier?: string | null;
  insurance_policy_no?: string | null;
  insurance_expires_at?: string;
  bond_amount?: string | null;
  bond_expires_at?: string;
  coi_on_file?: boolean;
  coi_filename?: string;
  compliance_issues?: string[];
}

export interface ContractorProfileForm {
  license_number: string;
  business_name: string;
  license_type: string;
  contact_name: string;
  email: string;
  phone: string;
  address: string;
  license_expires_at: string;
  insurance_carrier: string;
  insurance_policy_no: string;
  insurance_expires_at: string;
  bond_amount: string;
  bond_expires_at: string;
}

export interface RenewalItem {
  category_label: string;
  reference: string;
  bill_reference: string;
  entity_name: string;
  email?: string;
  address?: string;
  expires_at?: string;
  days_remaining: number;
  bill_exists?: boolean;
  payment_status?: string | null;
}

export interface UpcomingRenewals {
  summary: { total: number; business_licenses: number; compliance_programs: number; contractors: number };
  items: RenewalItem[];
}
