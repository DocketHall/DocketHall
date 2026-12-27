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

/** The citation data this module reads. */

import type { BillPayload } from '../../core/types.js';

/** What a failed request throws: api and publicFetch throw an Error. The casts in catch blocks rely on it. */
export type Thrown = Error;

/** A citation as GET /api/payments/bills sends it to staff. */
export interface CitationBill extends BillPayload {
  payer_email: string;
  description: string;
  dispute_status: '' | 'contested' | 'upheld' | 'dismissed' | 'waived';
  dispute_notes: string;
  dispute_contact_email: string;
  dispute_contact_phone: string;
  /** Only in the answer to a decision. */
  told?: string;
}
