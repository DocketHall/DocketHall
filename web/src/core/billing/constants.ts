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

import type { BillPayload } from '../types.js';

export interface Ledger {
  types: BillPayload['bill_type'][];
  noun: string;
  create: string;
  description: string;
  lines: string;
}

export const BILL_TYPE_LABELS: Record<string, string> = {
  utility: 'Utility Bill',
  citation: 'Municipal Citation',
  license: 'License Renewal',
  misc: 'Misc. Fee',
};

export const BILLS_PAGE_SIZE = 200;

// Wording for each ledger. `types` are the bill types it lists and can create.
export const LEDGERS: Record<'utility' | 'citation' | 'license', Ledger> = {
  utility: { types: ['utility'], noun: 'utility bill', create: 'Create Utility Bill', description: 'e.g. November Water/Sewer Statement', lines: 'Water Base & Usage: $42.00\nSewer Service: $23.00' },
  citation: { types: ['citation'], noun: 'citation', create: 'Issue Citation', description: 'e.g. Expired meter, 200 block of Main St', lines: 'Parking violation: $35.00\nAdministrative fee: $5.00' },
  license: { types: ['license', 'misc'], noun: 'license or fee', create: 'Create License Bill or Fee', description: 'e.g. 2027 Rental License Renewal', lines: 'Annual license: $75.00\nProcessing fee: $10.00' },
};

export const TYPE_CHOICES = {
  utility: 'Utility Bill (Water / Sewer / Trash)',
  citation: 'Municipal / Parking Citation',
  license: 'License Renewal (Pet / Business)',
  misc: 'Misc. City Fee',
};

export const EMPTY_FORM = {
  bill_type: 'utility',
  reference_number: '',
  account_number: '',
  payer_name: '',
  payer_email: '',
  service_address: '',
  description: '',
  amount_due: '',
  due_date: '',
  notes: '',
  gl_account_code: '',
};
