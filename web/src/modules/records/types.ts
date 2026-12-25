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

export interface RecordFile {
  id: number;
  filename: string;
  size_bytes: number;
  created_at: string;
  content_type?: string;
  web_page_url?: string;
  web_only?: boolean;
  archived?: boolean;
  archive_url?: string;
}

export interface RepositoryRecord {
  id: number;
  doc_number?: string;
  category: string;
  title: string;
  counterparty?: string;
  effective_date?: string;
  expiration_date?: string;
  renewal_notice_days?: number;
  status: string;
  tags?: string;
  notes?: string;
  is_public?: boolean;
  auto_unpublish_on_expire?: boolean;
  expiry_flag?: string;
  created_at?: string;
  files?: RecordFile[];
}

export interface FoiaRequest {
  id: number;
  request_number: string;
  requester_name?: string;
  requester_email?: string;
  requester_phone?: string;
  subject: string;
  description?: string;
  department?: string;
  status: string;
  due_date?: string;
  assigned_to?: string;
  fee_estimate?: string;
  response_notes?: string;
  fulfillment_filename?: string;
}

/** The FOIA request open in the dialog: what staff can edit, and which one it is. */
export interface EditingFoia {
  id: number;
  request_number: string;
  assigned_to: string;
  due_date: string;
  fee_estimate: string;
  response_notes: string;
}
