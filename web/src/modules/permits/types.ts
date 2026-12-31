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

import type {
  Catalog, Contractor, Parcel, PermitDetail, PermitType, PermitUse, QueueInspection, WorkflowStep,
} from './detailTypes.js';
import type { ComplianceProgram } from './complianceTypes.js';
import type { UpcomingRenewalsOut } from '../../core/apiTypes/index.js';

export type { WorkflowStep };

/** A review step still being waited on, as outstandingReviewTags describes it. */
export interface ReviewTag {
  id: number;
  label: string;
  stepName?: string;
  assignedTo?: string | null;
}

/** A permit as the review queue and the permit screens read it: the same answer as PermitDetail. */
export type PermitRecord = PermitDetail;

export type ScheduledInspection = QueueInspection;

/** A permit type, as the public catalog sends it. */
export type CatalogType = Omit<PermitType, 'workflow_template'>;

/** One use of a permit type, as the public catalog sends it. */
export type CatalogUse = Omit<PermitUse, 'gl_account_code'>;

/** The settings of the public catalog. */
export type PortalSettings = Catalog['settings'];

export interface PublicCatalog {
  settings: PortalSettings;
  types: CatalogType[];
  uses: CatalogUse[];
}

export type { ComplianceProgram, Parcel };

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
export type ContractorRegistration = Contractor;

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

export type UpcomingRenewals = UpcomingRenewalsOut;
