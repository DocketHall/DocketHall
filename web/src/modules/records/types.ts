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

import type { FoiaRequestOut, RecordOut, RecordsRequestReceiptOut, StaffRecordOut } from '../../core/apiTypes/index.js';

/** The records data this module reads. */

/** What a failed request throws: api and publicFetch throw an Error. The casts in catch blocks rely on it. */
export type Thrown = Error;

export type RepositoryRecord = StaffRecordOut;

/** A record as the public list sends it. */
export type PublicRecord = RecordOut;

/** A request as the staff routes send it. */
export type FoiaRequest = FoiaRequestOut;

/** A request as My Account lists it. */
export type AccountRecordsRequest = Pick<
  FoiaRequest,
  'id' | 'request_number' | 'subject' | 'department' | 'status' | 'due_date' | 'fee_estimate' | 'fulfillment_filename' | 'created_at' | 'updated_at'
>;

/** What POST /api/records/requests/public answers. */
export type RecordsRequestReceipt = RecordsRequestReceiptOut;

/** The FOIA request open in the dialog: what staff can edit, and which one it is. */
export interface EditingFoia {
  id: number;
  request_number: string;
  assigned_to: string;
  due_date: string;
  fee_estimate: string;
  response_notes: string;
}
