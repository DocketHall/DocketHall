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

/** The records data this module reads. */

/** What a failed request throws: api and publicFetch throw an Error. The casts in catch blocks rely on it. */
export type Thrown = Error;

export type RecordStatus = 'active' | 'pending' | 'expired' | 'archived' | 'superseded';

export interface RecordFile {
  id: number;
  document_id: number;
  title: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
  /** Staff routes only; empty for staff without records.manage. */
  uploaded_by?: string;
  /** The public list only, as are the next three. */
  web_page_url?: string;
  web_only?: boolean;
  archived?: boolean;
  archive_url?: string;
}

export interface RepositoryRecord {
  id: number;
  doc_number: string;
  category: string;
  title: string;
  counterparty: string;
  effective_date: string;
  expiration_date: string;
  renewal_notice_days: number;
  status: RecordStatus;
  tags: string;
  /** Staff routes only, as is the author; both empty for staff without records.manage. */
  notes?: string;
  created_by?: string;
  is_public: boolean;
  /** Marked public, but off the public list because it has expired. */
  hidden_as_expired?: boolean;
  auto_unpublish_on_expire: boolean;
  expiry_flag: '' | 'expired' | 'expiring_soon';
  created_at: string;
  updated_at: string;
  files: RecordFile[];
}

export type FoiaStatus = 'submitted' | 'in_review' | 'ready' | 'fulfilled' | 'denied';

/** A request as the staff routes send it. */
export interface FoiaRequest {
  id: number;
  request_number: string;
  requester_name: string;
  requester_email: string;
  requester_phone: string;
  subject: string;
  description: string;
  department: string;
  status: FoiaStatus;
  due_date: string;
  assigned_to: string;
  fee_estimate: string;
  response_notes: string;
  fulfillment_filename: string;
  fulfilled_at: string | null;
  created_at: string;
  updated_at: string;
  /** After an answer: whether the requester was emailed. */
  told?: string;
}

/** A request as My Account lists it. */
export type AccountRecordsRequest = Pick<
  FoiaRequest,
  'id' | 'request_number' | 'subject' | 'department' | 'status' | 'due_date' | 'fee_estimate' | 'fulfillment_filename' | 'created_at' | 'updated_at'
>;

/** What POST /api/records/requests/public answers. */
export type RecordsRequestReceipt = Pick<FoiaRequest, 'request_number' | 'subject' | 'status' | 'due_date' | 'created_at'>
  & { receipt_held_back?: boolean };

/** What the public lookup by request number answers. */
export type RecordsRequestStatus = Pick<
  FoiaRequest,
  'request_number' | 'subject' | 'department' | 'status' | 'due_date' | 'fee_estimate' | 'response_notes' | 'fulfillment_filename' | 'fulfilled_at' | 'created_at'
>;

/** The FOIA request open in the dialog: what staff can edit, and which one it is. */
export interface EditingFoia {
  id: number;
  request_number: string;
  assigned_to: string;
  due_date: string;
  fee_estimate: string;
  response_notes: string;
}
