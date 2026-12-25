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

/**
 * Shapes of the permit data that the screens in this module's subfolders read, as the routes in
 * api/app/modules/permits send it. A caught error is read `as Error`: `api()` only throws those.
 */

import type { Dispatch, SetStateAction } from 'react';
import type { UserPayload } from '../../core/types.js';
import type { useToast } from '../../core/toast.jsx';

export type ShowToast = ReturnType<typeof useToast>;

/** The signed-in user, with what My Account adds. */
export type Me = UserPayload & {
  first_name?: string;
  last_name?: string;
  addresses?: import('../../core/savedAddresses.js').SavedAddress[];
};

export interface ValuationBracket {
  max_valuation: number | null;
  base_fee: number;
  excess_over: number;
  rate_per_unit: number;
  unit_size: number;
  round_up_fraction: boolean;
}

export interface PortalSettings {
  general_instructions: string;
  required_documents_note: string;
  fee_schedule_url: string;
  fee_schedule_label: string;
  payment_instructions: string;
  payment_url: string;
  valuation_brackets: ValuationBracket[];
}

export interface CustomField {
  key: string;
  section?: string;
  label: string;
  type: string;
  required?: boolean;
  help_text?: string;
  options?: string[];
  rows?: string[];
}

export interface TemplateStep {
  step_name: string;
  department?: string;
  assigned_to?: string;
}

export interface PermitType {
  id: number;
  name: string;
  description?: string | null;
  kind?: string;
  expiration_rule?: string;
  required_fields?: string[];
  custom_fields?: CustomField[];
  workflow_template?: TemplateStep[];
  pricing_mode?: string;
  base_fee_cents?: number | null;
  state_surcharge_cents?: number;
  auto_issue_on_payment?: boolean;
  requires_as_built?: boolean;
  as_built_requirements_text?: string;
  as_built_approver_role?: string;
  comes_with_purchase?: boolean;
}

export interface ChecklistDocument {
  name: string;
  required: boolean;
  note: string;
}

/** One line of a permit's document checklist. */
export interface ChecklistItem extends ChecklistDocument {
  built_in: boolean;
  done: boolean;
}

export interface PermitUse {
  id: number;
  permit_type_id: number;
  name: string;
  description?: string | null;
  fee_amount?: string | null;
  requires_plans?: boolean;
  requires_coi?: boolean;
  requires_survey?: boolean;
  extra_documents?: ChecklistDocument[];
  gl_account_code?: string;
  upfront_fee_cents?: number | null;
  escrow_cents?: number;
}

export interface Catalog {
  settings: Partial<PortalSettings>;
  types: PermitType[];
  uses: PermitUse[];
}

export interface PermitDocument {
  id: number;
  doc_category: string;
  title: string;
  filename: string;
  size_bytes: number;
  uploaded_by: string;
  inspection_id: number | null;
  checklist_item?: string;
  revision_round: number;
  is_superseded: boolean;
}

export interface WorkflowStep {
  id: number;
  step_name: string;
  department: string;
  assigned_to: string;
  status: string;
  notes: string;
}

export interface ChecklistEntry {
  item?: string;
  label?: string;
  status?: string;
  note?: string;
}

export interface Inspection {
  id: number;
  permit_id: number;
  inspection_type: string;
  scheduled_date: string;
  requested_window: string;
  inspector: string;
  result: string;
  notes: string;
  checklist: ChecklistEntry[];
  signature_data: string;
  signed_by: string;
}

export interface PermitMessage {
  id: number;
  sender_username: string;
  sender_role: string;
  is_internal: boolean;
  body: string;
  created_at: string | null;
}

export interface ActivityEntry {
  id: number;
  action: string;
  actor: string;
  note: string;
  created_at: string | null;
}

export interface FeeEntry {
  id: number;
  entry_type: string;
  category: string;
  description: string;
  amount_cents: number;
  payment_method: string;
  reference_number: string;
  status: string;
  created_at: string | null;
}

export interface FeeSummary {
  fees_assessed_cents?: number;
  payments_cents?: number;
  waivers_cents?: number;
  balance_due_cents?: number;
  escrow_held_cents?: number;
  escrow_due_cents?: number;
}

/** Another permit this one depends on, enables or goes with. */
export interface LinkedPermit {
  link_id: number;
  permit_id: number;
  permit_number: string;
  permit_type_name: string;
  permit_use_name: string;
  status: string;
  property_address: string;
  project_name: string;
  direction: string;
}

export interface AbuttingOwner {
  name: string;
  address: string;
  parcel_id: string;
}

export interface PlanningData {
  complete_date?: string;
  extension_notice_date?: string;
  zoning_district?: string;
  neighbor_notice_sent_date?: string;
  planning_commission_date?: string;
  public_hearing_date?: string;
  council_hearing_date?: string;
  hearing_time?: string;
  hearing_place?: string;
  hearing_comments_to?: string;
  conditions_of_approval?: string;
  extended_60_days?: boolean;
  abutting_owners?: AbuttingOwner[];
  agenda_backlog_id?: number;
}

export interface StatutoryClockData {
  started?: boolean;
  statutory_days?: number;
  deadline_date?: string;
  days_remaining?: number | null;
  urgency?: string;
}

export type CustomData = Record<string, unknown>;

/** A permit with everything recorded on it. */
export interface PermitDetail {
  id: number;
  permit_number: string;
  applicant_username: string;
  permit_type_id: number | null;
  permit_use_id: number | null;
  permit_type_name: string;
  permit_use_name: string;
  applicant_name: string;
  applicant_email: string;
  applicant_phone: string;
  property_address: string;
  building_name: string;
  suite_name: string;
  parcel_id: string;
  owner_name: string;
  contractor_id: number | null;
  contractor_name: string;
  contractor_license: string;
  project_description: string;
  project_name: string;
  estimated_value: string;
  accepted_terms: boolean;
  status: string;
  fee_amount: string;
  payment_status: string;
  review_notes: string;
  assigned_to: string;
  created_at: string | null;
  issued_at: string | null;
  closed_at: string | null;
  expires_at: string | null;
  assessment_final_date: string | null;
  permit_kind: string;
  custom_data: CustomData;
  planning_data: PlanningData;
  as_built_status: string;
  as_built_approved_by: string;
  as_built_approved_at: string | null;
  as_built_requirements_text: string;
  requires_as_built: boolean;
  parcel_verified: boolean;
  certificate_override_at: string | null;
  /** The server's answer on the certificate of occupancy; see certificate_rule.py. */
  certificate_of_occupancy: 'passed' | 'override' | 'needs_reason' | '';
  statutory_clock: StatutoryClockData;
  linked_permits: LinkedPermit[];
  unmet_prerequisites: LinkedPermit[];
  documents: PermitDocument[];
  document_checklist: ChecklistItem[];
  missing_documents: string[];
  workflow_steps: WorkflowStep[];
  inspections: Inspection[];
  messages: PermitMessage[];
  activity_log: ActivityEntry[];
  fee_entries: FeeEntry[];
  fee_summary: FeeSummary;
  watchers: { user_id: number }[];
}

export interface StaffUser {
  id: number;
  username: string;
  role?: string;
  title?: string;
  email?: string;
  can_manage_permits?: boolean;
}

export interface ContractorDocument {
  id: number;
  doc_category?: string;
  title?: string;
  filename: string;
  revision_round?: number;
  is_superseded?: boolean;
}

export interface Contractor {
  id: number;
  license_number: string;
  business_name: string;
  license_type?: string;
  contact_name?: string;
  email?: string;
  phone?: string;
  address?: string;
  license_expires_at?: string;
  insurance_carrier?: string;
  insurance_policy_no?: string;
  insurance_expires_at?: string;
  bond_amount?: string;
  bond_expires_at?: string;
  status?: string;
  notes?: string;
  coi_on_file?: boolean;
  coi_filename?: string;
  documents?: ContractorDocument[];
  compliant?: boolean;
  expiring_soon?: boolean;
  compliance_issues: string[];
}

/** What a license lookup says about a contractor. */
export interface ContractorCheck {
  matched: boolean;
  compliant: boolean;
  issues: string[];
  contractor: {
    id: number;
    coi_on_file?: boolean;
    coi_filename?: string;
    insurance_expires_at?: string;
  } | null;
}

export interface Parcel {
  id: number;
  parcel_id: string;
  address: string;
  building_name?: string;
  suite_name?: string;
  owner_name?: string;
  lot?: string;
  block?: string;
  section?: string;
  notes?: string;
  zoning_district?: string;
  latitude: number | null;
  longitude: number | null;
}

/** A parcel as the map lists it, with what is open on it. */
export interface MapParcel extends Parcel {
  active_permits: number;
  open_code_cases: number;
}

export interface Survey {
  id: number;
  survey_type: string;
  survey_date: string | null;
  surveyor_name: string;
  filename: string;
  permit_number: string;
  created_at?: string | null;
  year?: number | null;
}

export interface ComplianceProgram {
  id: number;
  program_type: string;
  unit_count: number;
  owner_name: string;
  local_agent_name: string;
  next_inspection_date: string;
  last_result: string;
  due_status: string;
}

export interface CodeCase {
  id: number;
  complaint_number: string;
  ordinance_section: string;
  status: string;
  enforcement_stage: string;
  nov_compliance_deadline: string | null;
  reinspection_date: string | null;
}

/** Everything recorded at one property. `parcel.id` is null when the property is not registered. */
export interface PropertyProfile {
  parcel: Omit<Parcel, 'id'> & { id: number | null };
  permits: (Pick<PermitDetail, 'id' | 'permit_number' | 'permit_type_name' | 'permit_use_name' | 'status' | 'created_at'>
    & { contractor_name?: string; contractor_license?: string })[];
  inspections: (Pick<Inspection, 'id' | 'inspection_type' | 'scheduled_date' | 'inspector' | 'result' | 'notes'> & { permit_number: string })[];
  compliance_programs: ComplianceProgram[];
  code_enforcement: CodeCase[];
  surveys?: Survey[];
}

/** What `useRecordForm` hands back, for one set of values. */
export interface RecordForm<T> {
  form: T;
  setForm: Dispatch<SetStateAction<T>>;
  changes: () => Partial<T>;
  markSaved: () => void;
  reset: () => void;
}
