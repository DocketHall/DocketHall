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

import type { BillPayload, JsonAnswer, UserPayload } from '../types.js';

export interface AddressChecks {
  enabled: boolean;
  connections: string[];
  must_live_there?: boolean;
}

export interface AccountSummary {
  user: UserPayload;
  address_checks?: AddressChecks;
  enabled_modules?: string[];
  stripe_enabled?: boolean;
  external_payment_url?: string;
  bills?: (BillPayload & { bill_type: string })[];
  /** Also a list for each module with a part on the page, under the name it gives there. */
  [list: string]: JsonAnswer;
}

/** Something on the account that can be paid online. */
export interface UnpaidItem {
  key: string;
  item_type: string;
  item_id: number;
  label: string;
  fee_amount: string;
  bill_type?: string;
  reference_number?: string;
  detail?: string;
  service_address?: string;
  view?: { label: string; to?: string; tab?: string; href?: string };
}
