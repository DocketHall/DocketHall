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
  department: string;
  assigned_to: string;
}

export type PermitKind = 'construction' | 'annual_license';

export interface PermitType {
  id: number;
  name: string;
  description: string;
  sort_order: number;
  is_active: boolean;
  kind: PermitKind;
  expiration_rule: 'none' | 'calendar_year' | 'one_year';
  required_fields: string[];
  custom_fields: CustomField[];
  /** Left out of the catalog that applicants and the public get. */
  workflow_template?: TemplateStep[];
  pricing_mode: 'fixed_instant' | 'base_plus_review' | 'quote_required' | 'valuation';
  base_fee_cents: number | null;
  state_surcharge_cents: number;
  auto_issue_on_payment: boolean;
  requires_as_built: boolean;
  as_built_requirements_text: string;
  as_built_approver_role: AsBuiltRole;
  comes_with_purchase: boolean;
}

export type AsBuiltRole = 'building_inspector' | 'city_engineer' | 'zoning_admin' | 'clerk';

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
  description: string;
  fee_amount: string;
  requires_plans: boolean;
  requires_coi: boolean;
  requires_survey: boolean;
  gives_occupancy: boolean;
  extra_documents: ChecklistDocument[];
  sort_order: number;
  is_active: boolean;
  /** Left out of the catalog that applicants and the public get. */
  gl_account_code?: string;
  upfront_fee_cents: number | null;
  escrow_cents: number;
}

export interface Catalog {
  /** Complete from the server; empty in what a screen holds until it arrives. */
  settings: Partial<PortalSettings>;
  types: PermitType[];
  uses: PermitUse[];
}

export interface PermitDocument {
  id: number;
  permit_id: number;
  doc_category: string;
  title: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_by: string;
  created_at: string;
  inspection_id: number | null;
  checklist_item: string;
  revision_round: number;
  is_superseded: boolean;
}

export type WorkflowStatus = 'pending' | 'in_progress' | 'approved' | 'revisions_required' | 'na';

export interface WorkflowStep {
  id: number;
  permit_id: number;
  step_name: string;
  department: string;
  assigned_to: string;
  status: WorkflowStatus;
  notes: string;
  completed_at: string | null;
  created_at: string;
}

export interface ChecklistEntry {
  item: string;
  status: 'pending' | 'pass' | 'fail' | 'na';
  note: string;
  /** Read in place of `item` when that is empty. The server does not write it now; older saved rows may. */
  label?: string;
}

export type InspectionResult = 'scheduled' | 'passed' | 'failed' | 'partial' | 'cancelled';

export interface Inspection {
  id: number;
  permit_id: number;
  inspection_type: string;
  scheduled_date: string;
  requested_window: string;
  inspector: string;
  result: InspectionResult;
  /** What the visit is now: the result, or how far a visit still to come has got. */
  state: 'requested' | 'planned' | InspectionResult;
  state_words: string;
  notes: string;
  checklist: ChecklistEntry[];
  signature_data: string;
  signed_by: string;
  completed_at: string | null;
  created_at: string;
}

/** What PATCH /inspections/{id} accepts from these screens. The server turns an unknown status into pending. */
export interface InspectionChanges {
  result?: string;
  accept_request?: boolean;
  scheduled_date?: string;
  requested_window?: string;
  inspector?: string;
  notes?: string;
  checklist?: (Omit<ChecklistEntry, 'status'> & { status: string })[];
}

/** An inspection as GET /inspections/queue lists it. */
export interface QueueInspection extends Inspection {
  permit_number: string;
  property_address: string;
  permit_type_name: string;
}

export interface PermitMessage {
  id: number;
  permit_id: number;
  sender_username: string;
  sender_role: string;
  is_internal: boolean;
  body: string;
  created_at: string;
}

export interface ActivityEntry {
  id: number;
  action: string;
  actor: string;
  note: string;
  created_at: string;
}

export interface FeeEntry {
  id: number;
  permit_id: number;
  entry_type: 'fee' | 'payment' | 'refund' | 'waiver' | 'escrow_deposit' | 'escrow_refund' | 'adjustment';
  category: 'base_permit' | 'state_surcharge' | 'admin' | 'planner' | 'engineer' | 'consultant' | 'other';
  description: string;
  amount_cents: number;
  payment_method: string;
  reference_number: string;
  /** Blank for someone who does not manage permits, as are the notes. */
  recorded_by: string;
  notes: string;
  status: 'unpaid' | 'paid' | 'waived';
  invoice_ref: string;
  paid_at: string | null;
  /** On a payment, the fee line it was recorded against. */
  paid_fee_id?: number | null;
  /** On an unpaid fee line, what is still owed on it. */
  owed_cents?: number;
  created_at: string;
}

export interface FeeSummary {
  fees_assessed_cents: number;
  payments_cents: number;
  overpaid_cents?: number;
  waivers_cents: number;
  refunds_cents: number;
  balance_due_cents: number;
  /** What a denied, withdrawn, revoked or cancelled permit left unpaid. The city does not ask for it. */
  not_collected_cents?: number;
  escrow_deposited_cents: number;
  escrow_refunded_cents: number;
  escrow_held_cents: number;
  escrow_required_cents: number;
  escrow_due_cents: number;
}

/** Another permit this one depends on, enables or goes with. */
export interface LinkedPermit {
  link_id: number;
  permit_id: number;
  permit_number: string;
  permit_type_name: string;
  permit_use_name: string;
  status: PermitStatus;
  property_address: string;
  project_name: string;
  direction: 'prerequisite' | 'enables' | 'related';
  link_type: 'related' | 'enables';
  notes: string;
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
  started: boolean;
  /** Sent, with the extension, once the application is complete. */
  complete_date?: string;
  extended_60_days?: boolean;
  statutory_days: number;
  deadline_date: string;
  days_remaining: number | null;
  urgency: 'not_started' | 'completed' | 'overdue' | 'warning' | 'ok';
}

export type CustomData = Record<string, unknown>;

export type PermitStatus = 'draft' | 'submitted' | 'under_review' | 'needs_info' | 'approved' | 'issued' | 'denied'
  | 'closed' | 'revoked' | 'withdrawn' | 'expired' | 'cancelled';

/** A permit with everything recorded on it. */
export interface PermitDetail {
  id: number;
  permit_number: string;
  applicant_user_id: number | null;
  applicant_username: string;
  /** The member of staff who entered it for somebody else. Only staff are told. */
  entered_by?: string;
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
  status: PermitStatus;
  fee_amount: string;
  payment_status: 'unpaid' | 'paid' | 'waived' | 'refunded';
  review_notes: string;
  /** Blank for someone who does not manage permits, as is who it is assigned to. */
  reviewed_by: string;
  assigned_to: string;
  created_at: string;
  updated_at: string;
  issued_at: string | null;
  closed_at: string | null;
  /** A date, as YYYY-MM-DD. */
  expires_at: string | null;
  assessment_final_date: string | null;
  permit_kind: PermitKind;
  renewed_from_id: number | null;
  /** A renewal of this permit was revoked, so only staff can renew it. */
  renewal_revoked: boolean;
  renewable: boolean;
  /** Why the permit was revoked, or blank. */
  revocation_reason: string;
  /** The status reinstating gives back. Blank when staff cannot reinstate it, and for applicants. */
  revoked_from_status: PermitStatus | '';
  /** It came with a purchase, so it is revoked by cancelling that. False for applicants. */
  purchased: boolean;
  custom_data: CustomData;
  planning_data: PlanningData;
  as_built_status: 'not_required' | 'pending_submission' | 'under_review' | 'approved' | 'revision_requested';
  as_built_approved_by: string;
  as_built_approved_at: string | null;
  as_built_requirements_text: string;
  as_built_approver_role: AsBuiltRole;
  as_built_approver_job: string;
  /** The usernames of those who may decide on the drawing. Empty for the applicant. */
  as_built_deciders: string[];
  requires_as_built: boolean;
  parcel_verified: boolean;
  certificate_override_at: string | null;
  /** The server's answer on the certificate of occupancy; see certificate_rule.py. */
  certificate_of_occupancy: 'passed' | 'override' | 'needs_reason' | '';
  /** "Certificate of Occupancy" or "Certificate of Completion", by the permit item. */
  certificate_name?: string;
  /** What is unfinished about its inspections, in sentences. Closing it then needs the override. Empty for applicants. */
  closing_inspection_issues?: string[];
  /** Only in the answer to a change that is news to the applicant. Whether they were emailed, in words. */
  told?: string;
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
  as_built_note?: string;
  unassessed_listed_fee?: string;
  fee_entries: FeeEntry[];
  fee_summary: FeeSummary;
  watchers: { user_id: number; username: string; role: string; email: string }[];
}

export interface StaffUser {
  id: number;
  username: string;
  role: string;
  title: string;
  email: string;
}

export interface ContractorDocument {
  id: number;
  contractor_id: number;
  doc_category: string;
  title: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_by: string;
  revision_round: number;
  is_superseded: boolean;
  created_at: string;
}

/** A whole registration, as staff and its own holder get it. */
export interface Contractor {
  /** Only in the answer to an approval. */
  told?: string;
  id: number;
  license_number: string;
  business_name: string;
  license_type: string;
  contact_name: string;
  email: string;
  phone: string;
  address: string;
  /** Dates are YYYY-MM-DD, or blank. */
  license_expires_at: string;
  insurance_carrier: string;
  insurance_policy_no: string;
  insurance_expires_at: string;
  bond_amount: string;
  bond_expires_at: string;
  status: 'active' | 'pending' | 'suspended' | 'expired' | 'revoked';
  notes: string;
  coi_on_file: boolean;
  /** An insurance date that has not passed, or with no date, a certificate on file. */
  insured: boolean;
  coi_filename: string;
  coi_content_type: string;
  coi_size_bytes: number;
  documents: ContractorDocument[];
  compliant: boolean;
  expiring_soon: boolean;
  compliance_issues: string[];
  created_at: string;
  updated_at: string;
}

/** One line of GET /contractors/registered, the list an applicant picks from. */
export type RegisteredContractor = Pick<
  Contractor, 'id' | 'license_number' | 'business_name' | 'license_type' | 'coi_on_file' | 'compliant'
> & { insurance_expired?: boolean };

/** What a license lookup says about a contractor. */
export interface ContractorCheck {
  matched: boolean;
  compliant: boolean;
  issues: string[];
  /** Why nothing matched a license or id. */
  message?: string;
  /** Someone who does not manage permits gets only the fields that are always there. */
  contractor: (Pick<
    Contractor,
    'id' | 'license_number' | 'business_name' | 'license_type' | 'status' | 'coi_on_file' | 'insured' | 'compliant'
    | 'expiring_soon' | 'compliance_issues'
  > & Partial<Contractor>) | null;
}

export interface Parcel {
  id: number;
  parcel_id: string;
  address: string;
  building_name: string;
  suite_name: string;
  owner_name: string;
  lot: string;
  block: string;
  section: string;
  notes: string;
  zoning_district: string;
  latitude: number | null;
  longitude: number | null;
}

/** What both parcel lists send, enough to find and open one. */
export type ListedParcel = Pick<Parcel, 'id' | 'parcel_id' | 'address' | 'owner_name'>;

/** A parcel as GET /parcels/map lists it, with what is open on it. */
export interface MapParcel extends Pick<
  Parcel, 'id' | 'parcel_id' | 'address' | 'owner_name' | 'zoning_district' | 'latitude' | 'longitude'
> {
  active_permits: number;
  /** null when the cases could not be counted. */
  open_code_cases: number | null;
}

/** A survey as GET /surveys/lookup names the latest one. */
export interface SurveyLookup {
  id: number;
  survey_type: string;
  survey_date: string | null;
  year: number | null;
  surveyor_name: string;
  filename: string;
  permit_number: string;
}

/** A survey on a property's profile. */
export interface Survey extends Omit<SurveyLookup, 'year'> {
  property_id: number;
  permit_id: number | null;
  notes: string;
  uploaded_by: string;
  created_at: string;
}

export interface ComplianceProgram {
  /** Whether its certificate can be opened, or first needs an administrator's reason. */
  certificate_state: 'passed' | 'override' | 'needs_reason';
  id: number;
  program_type: string;
  property_address: string;
  parcel_id: string;
  unit_count: number;
  owner_name: string;
  local_agent_name: string;
  local_agent_phone: string;
  local_agent_email: string;
  cycle_months: number;
  /** Dates are YYYY-MM-DD, or blank. */
  last_inspected_date: string;
  next_inspection_date: string;
  last_result: 'pending' | 'passed' | 'failed' | 'conditional';
  inspector: string;
  certificate_number: string;
  status: ComplianceStatus;
  notes: string;
  /** The status itself when the program is not active. */
  due_status: Exclude<ComplianceStatus, 'active'> | 'unscheduled' | 'overdue' | 'due_soon' | 'ok';
  days_until_due: number | null;
  certificate_override_at: string | null;
  created_at: string;
  updated_at: string;
}

export type ComplianceStatus = 'active' | 'non_compliant' | 'suspended' | 'inactive';

export interface CodeCase {
  id: number;
  complaint_number: string;
  subject_property_address: string;
  ordinance_section: string;
  status: string;
  enforcement_stage: string;
  nov_compliance_deadline: string;
  reinspection_date: string;
  citation_amount: string;
  conduct_description: string;
  created_at: string;
}

/** Everything recorded at one property. `parcel.id` is null when the property is not registered. */
export interface PropertyProfile {
  parcel: Omit<Parcel, 'id'> & { id: number | null };
  permits: Pick<
    PermitDetail,
    'id' | 'permit_number' | 'permit_type_name' | 'permit_use_name' | 'status' | 'applicant_name' | 'contractor_name'
    | 'contractor_license' | 'property_address' | 'parcel_id' | 'estimated_value' | 'fee_amount' | 'payment_status'
    | 'created_at' | 'issued_at'
  >[];
  inspections: (Pick<
    Inspection,
    'id' | 'permit_id' | 'inspection_type' | 'scheduled_date' | 'inspector' | 'result' | 'notes' | 'completed_at'
  > & { permit_number: string })[];
  compliance_programs: ComplianceProgram[];
  code_enforcement: CodeCase[];
  surveys: Survey[];
}

/** What `useRecordForm` hands back, for one set of values. */
export interface RecordForm<T> {
  form: T;
  setForm: Dispatch<SetStateAction<T>>;
  changes: () => Partial<T>;
  markSaved: () => void;
  reset: () => void;
}
