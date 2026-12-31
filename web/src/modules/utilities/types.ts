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

/** The utility billing data this module reads. */

import type { StaffBill, WhileTyped } from '../../core/types.js';
import type {
  CsvBatchResultOut,
  StaffBillLineOut,
  StatementBatchOut,
  TaxRollOut,
  UtilityAccountOut,
  UtilityOutsideRateOut,
  UtilitySettingsOut,
} from '../../core/apiTypes/index.js';

/** What a failed request throws: api and publicFetch throw an Error. The casts in catch blocks rely on it. */
export type Thrown = Error;

export type FixedCharge = StaffBillLineOut;

/** One whole set of water and sewer rates. */
export type RateValues = UtilityOutsideRateOut;

export type UtilitySettings = WhileTyped<UtilitySettingsOut, 'late_penalty_pct' | 'late_fee_flat' | 'late_fee_grace_days' | 'tax_cert_min_balance' | 'tax_cert_admin_fee'>;

/** An account (row_to_account in api/app/modules/utilities/common.py). Money and readings are numbers, in dollars. */
export type UtilityAccount = UtilityAccountOut;

/** A utility bill in the staff ledger, from `/api/payments/bills`. */
export type UtilityBill = StaffBill;

export type StatementBatch = StatementBatchOut;

export type CsvBatchResult = CsvBatchResultOut;

/** A row of the tax roll: an account still to be certified, or one that was. */
export interface TaxRollEntry {
  account_id: number;
  account_number: string;
  customer_name: string;
  parcel_id: string;
  service_address: string;
  status: string;
  utility_balance: number;
  admin_fee: number;
  total_certified: number;
  tax_certified_year: number | null;
  /** Only on a certified row */
  certified_at?: string;
}

/** `/api/utilities/tax-certification`. Optional fields are absent only from the screen's empty starting value. */
export type TaxRoll = TaxRollOut;
