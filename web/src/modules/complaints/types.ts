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
import type { UserPayload } from '../../core/types.js';
import type {
  AssetSummaryOut,
  ComplaintAssetOut,
  ComplaintDocumentOut,
  ComplaintStatsOut,
  FiledComplaintOut,
  PublicComplaintOut,
  ReinspectionOut,
  ReinspectionQueueOut,
  StaffComplaintOut,
  StaffWorkOrderOut,
} from '../../core/apiTypes/index.js';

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

export type ComplaintDocument = ComplaintDocumentOut;

export type Reinspection = ReinspectionOut;

/**
 * A case. The fields every route sends are required; the optional ones come only to staff and to the signed-in
 * person who filed. Dates and times that are not set are "".
 */
export type Complaint = StaffComplaintOut;

/** A case in `/api/complaints/reinspections/queue` (reinspections.py): a few of its columns, and no more. */
export type PublicComplaint = PublicComplaintOut;

/** A case that has just been filed: by the public, or by somebody signed in. */
export type FiledComplaint = FiledComplaintOut | Complaint;

export type ReinspectionDue = ReinspectionQueueOut;

/** A work order as staff see it (work_orders.py). */
export type WorkOrder = StaffWorkOrderOut;

/** An asset (asset_inventory.py). Dates that are not set are "". */
export type Asset = ComplaintAssetOut;

export type AssetSummaryData = AssetSummaryOut;

export type QueueStatsData = ComplaintStatsOut;

/** A city code section a case can be linked to. */
export interface CodeSection {
  id: number;
  section_number: string;
  title: string;
  summary: string;
  label: string;
}
