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

/** What GET /api/my-account/summary sends (api/app/my_account.py). */

import type { AccountUser, ModuleList } from '../componentTypes.js';
import type { BillPayload } from '../types.js';

export interface AddressChecks {
  enabled: boolean;
  connections: string[];
  must_live_there: boolean;
}

/** A bill on My Account (api/app/payments/my_bills.py): the billed person's own view, with what is still owed. */
export interface AccountBill extends Pick<BillPayload,
  'id' | 'reference_number' | 'bill_type' | 'account_number' | 'service_address' | 'amount_due'
  | 'due_date' | 'payment_status' | 'created_at' | 'amount_paid'> {
  description: string;
  /** "" unless the bill is unpaid or partly paid */
  balance_due: string;
}

/** `/api/my-account/summary`. Each module adds lists of its own, under names core does not know. */
export interface AccountData {
  [list: string]: unknown;
  user?: AccountUser;
  counts?: Record<string, number | undefined>;
  bills?: AccountBill[];
  /** `label` is "" for a topic of a module that is gone. */
  subscriptions?: { topic: string; label: string; created_at: string | null }[];
  form_submissions?: unknown[];
  module_lists?: ModuleList[];
  enabled_modules?: string[];
  /** The names of the modules left out because of a fault. */
  unavailable?: string[];
  address_checks?: AddressChecks;
  stripe_enabled?: boolean;
  /** "" when the city has none */
  external_payment_url?: string;
}

/** Something on the account that can be paid online, with where to look at it. */
export interface UnpaidItem {
  key: string;
  item_type: string;
  item_id: number;
  label: string;
  amount_cents: number;
  bill_type?: string;
  reference_number: string;
  detail?: string;
  service_address?: string;
  view: { label: string; to?: string; tab?: string; href?: string };
}
