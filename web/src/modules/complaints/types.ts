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
export type Thrown = Error;

/** An open form and the values it was opened with, so a save sends only edits. */
export interface Edit<F> {
  base: F;
  form: F;
}

export interface ComplaintMessage {
  id: number;
  body: string;
  sender_username?: string;
  is_internal?: boolean;
  created_at: string;
}

export interface ComplaintDocument {
  id: number;
  filename: string;
  doc_category: string;
  size_bytes: number;
  is_confidential: boolean;
  pending_review?: boolean;
}

export interface Reinspection {
  id: number;
  inspect_date: string;
  inspector: string;
  outcome: string;
  notes?: string;
}

export interface Complaint extends ComplaintPayload {
  created_at: string;
  is_anonymous?: boolean;
  complainant_name?: string;
  complainant_email?: string;
  complainant_phone?: string;
  complainant_address?: string;
  subject_person_name?: string;
  conduct_description: string;
  assigned_to?: string;
  assisting_agency?: string;
  investigation_report?: string;
  internal_notes?: string;
  council_meeting_date?: string;
  final_resolution?: string;
  code_section_id?: number | null;
  linked_code_section?: { section_number: string; title: string; summary?: string } | null;
  reinspection_date?: string;
  citation_amount?: string;
  nov_issued_at?: string;
  nov_observed_violation?: string;
  nov_compliance_deadline?: string;
  nov_issuing_official?: string;
  nov_violation_datetime?: string;
  nov_required_action?: string;
  date_observed?: string;
  intake_channel?: string;
  is_overdue?: boolean;
  restricted_document_count?: number;
  /** Given once, to whoever filed, for adding attachments. */
  upload_token?: string;
  messages?: ComplaintMessage[];
  documents?: ComplaintDocument[];
  reinspections?: Reinspection[];
}

export interface WorkOrder {
  id: number;
  work_order_number: string;
  status: string;
  priority?: string;
  category?: string;
  asset_id?: string;
  location?: string;
  description?: string;
  assigned_crew?: string;
  estimated_cost?: string;
  completion_notes?: string;
}

/** What the public is told about a service request. */
export interface ServiceRequestStatus {
  work_order_number: string;
  status: string;
  category: string;
  assigned_crew?: string;
  completion_notes?: string;
}

export interface Asset {
  id: number;
  asset_tag: string;
  name: string;
  category: string;
  location: string;
  status: string;
  condition: string;
  manufacturer: string;
  model_serial: string;
  installed_date: string;
  warranty_expires: string;
  maintenance_interval_days: number;
  last_maintained_at: string;
  next_maintenance_due?: string | null;
  is_pm_due?: boolean;
  notes: string;
  open_work_orders: number;
  total_work_orders: number;
}

export interface AssetSummaryData {
  total: number;
  operational: number;
  needs_attention: number;
  pm_due: number;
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
