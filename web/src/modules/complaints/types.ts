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

/** The complaint data this module reads. Fields the public log leaves out are optional. */

import type { SavedAddress } from '../../core/savedAddresses.js';
import type { ComplaintPayload, UserPayload } from '../../core/types.js';

/** The signed-in person, with the addresses the forms offer. */
export type Resident = UserPayload & { addresses?: SavedAddress[] };

/** What a failed request throws: api and publicFetch throw an Error. The casts in catch blocks rely on it. */
export type Thrown = Error & { status?: number };

/** An open form and the values it was opened with, so a save sends only edits. */
export interface Edit<F> {
  base: F;
  form: F;
  /** What a field with typing in it held before, once a refresh has changed `base`. */
  opened?: F;
}

/** Staff and the person who filed get messages; the public log has none (api/app/modules/complaints/case_view.py). */
export interface ComplaintMessage {
  id: number;
  complaint_id: number;
  /** "City Staff" for the person who filed, unless the message is theirs */
  sender_username: string;
  sender_role: string;
  is_internal: boolean;
  body: string;
  created_at: string;
}

export interface ComplaintDocument {
  id: number;
  complaint_id: number;
  doc_category: 'evidence' | 'investigation_report' | 'notice_of_violation' | 'correspondence' | 'other';
  is_confidential: boolean;
  /** The public log and the answer to an anonymous or public filing leave these two out. */
  pending_review?: boolean;
  uploaded_by?: string;
  title: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
}

export interface Reinspection {
  id: number;
  complaint_id: number;
  inspect_date: string;
  inspector: string;
  outcome: 'scheduled' | 'in_compliance' | 'non_compliant' | 'extended';
  notes: string;
  created_at: string;
}

export interface ComplaintActivity {
  id: number;
  complaint_id: number;
  action: string;
  /** Left out of what the public is sent */
  actor_username?: string;
  is_internal: boolean;
  note: string;
  created_at: string;
}

/**
 * A case. The fields every route sends are required; the optional ones come only to staff and to the signed-in
 * person who filed. Dates and times that are not set are "".
 */
export interface Complaint extends ComplaintPayload {
  /** Only in the answer to sending it in: no receipt was emailed. */
  receipt_held_back?: boolean;
  intake_channel: 'written' | 'oral' | 'anonymous';
  is_anonymous: boolean;
  is_real_property_complaint: boolean;
  subject_person_name: string;
  conduct_description: string;
  date_observed: string;
  assisting_agency: string;
  investigation_report: string;
  nov_issued_at: string;
  nov_issuing_official: string;
  nov_violation_datetime: string;
  nov_required_action: string;
  nov_compliance_deadline: string;
  hearing_requested_at: string;
  council_meeting_date: string;
  final_resolution: string;
  resolved_at: string;
  created_at: string;
  updated_at: string;
  code_section_id: number | null;
  reinspection_date: string;
  citation_amount: string;
  citation_issued_at: string;
  linked_code_section: {
    id: number;
    section_number: string;
    title: string;
    summary: string;
    chapter_number: string;
    chapter_title: string;
  } | null;
  documents: ComplaintDocument[];
  activity: ComplaintActivity[];
  messages: ComplaintMessage[];
  reinspections: Reinspection[];
  complainant_user_id?: number | null;
  /** This and the other complainant fields are "" for staff without complaints.view_private. */
  complainant_username?: string;
  complainant_name?: string;
  complainant_email?: string;
  complainant_phone?: string;
  complainant_address?: string;
  assigned_to?: string;
  internal_notes?: string;
  nov_observed_violation?: string;
  can_view_private?: boolean;
  /** Sent to staff only. */
  restricted_document_count?: number;
  /** After a change of status: whether the person who complained was emailed. */
  told?: string;
  /** Those made from this complaint. Sent to staff only. */
  work_orders?: Pick<WorkOrder, 'id' | 'work_order_number' | 'status'>[];
  /** Only in the answer to a public message from staff: whether the person who complained was emailed. */
  complainant_emailed?: boolean;
  /** Given once, to whoever filed without an account, for adding attachments. */
  upload_token?: string;
}

/** A case in `/api/complaints/reinspections/queue` (reinspections.py): a few of its columns, and no more. */
export interface ReinspectionDue extends ComplaintPayload {
  reinspection_date: string;
  nov_compliance_deadline: string;
  assigned_to: string;
  is_overdue: boolean;
}

/** A work order as staff see it (work_orders.py). */
export interface WorkOrder {
  id: number;
  work_order_number: string;
  source_complaint_id: number | null;
  status: 'open' | 'assigned' | 'in_progress' | 'completed' | 'cancelled';
  priority: 'low' | 'normal' | 'high' | 'emergency' | 'urgent';
  category: string;
  asset_id: string;
  asset_record_id: number | null;
  location: string;
  description: string;
  assigned_crew: string;
  estimated_cost: string;
  reporter_name: string;
  reporter_email: string;
  completion_notes: string;
  completed_at: string;
  created_at: string;
  updated_at: string;
  latitude: number | null;
  longitude: number | null;
  has_photo?: boolean;
  /** After a change of status: whether whoever reported it was emailed. */
  told?: string;
}

/** What the public is told about a service request (WorkOrderStatusOut in answers.py). */
export interface ServiceRequestStatus {
  /** Only in the answer to sending it in: no receipt was emailed. */
  receipt_held_back?: boolean;
  work_order_number: string;
  status: WorkOrder['status'];
  category: string;
  location: string;
  priority: WorkOrder['priority'];
  assigned_crew: string;
  completed_at: string;
  created_at: string;
  /** Staff's answer, "" until they write one. */
  completion_notes: string;
}

/** An asset (asset_inventory.py). Dates that are not set are "". */
export interface Asset {
  id: number;
  asset_tag: string;
  name: string;
  category: string;
  location: string;
  status: 'operational' | 'needs_maintenance' | 'out_of_service' | 'retired';
  condition: 'excellent' | 'good' | 'fair' | 'poor' | 'critical';
  manufacturer: string;
  model_serial: string;
  installed_date: string;
  warranty_expires: string;
  maintenance_interval_days: number;
  last_maintained_at: string;
  next_maintenance_due: string;
  is_pm_due: boolean;
  notes: string;
  created_at: string;
  updated_at: string;
  open_work_orders: number;
  total_work_orders: number;
}

export interface AssetSummaryData {
  total: number;
  operational: number;
  needs_attention: number;
  pm_due: number;
  /** Those due that have no unfinished work order. */
  pm_to_order: number;
}

export interface QueueStatsData {
  total: number;
  open_count: number;
  overdue_nov_count: number;
  avg_resolution_days: number | null;
}

/** A city code section a case can be linked to. */
export interface CodeSection {
  id: number;
  section_number: string;
  title: string;
  summary: string;
  label: string;
}
