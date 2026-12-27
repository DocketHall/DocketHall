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

import type { ImportError } from '../../core/componentTypes.js';
import type { StaffBill } from '../../core/types.js';

/** What a failed request throws: api and publicFetch throw an Error. The casts in catch blocks rely on it. */
export type Thrown = Error;

/** A number input holds text while it is edited. */
type Amount = number | string;

export interface FixedCharge {
  label: string;
  amount: Amount;
}

/** One whole set of water and sewer rates. */
export interface RateValues {
  water_rate_per_unit: Amount;
  water_unit_divisor: Amount;
  water_min_charge: Amount;
  water_tiers: unknown[];
  sewer_rate_per_unit: Amount;
  sewer_unit_divisor: Amount;
  sewer_min_charge: Amount;
  fixed_charges: FixedCharge[];
  /** The city does not charge for this usage, so a rate of $0 does not stop the billing. */
  water_zero_ok: boolean;
  sewer_zero_ok: boolean;
}

export interface UtilitySettings extends RateValues {
  utility_name: string;
  utility_address_line1: string;
  utility_address_line2: string;
  billing_phone: string;
  water_emergency_phone: string;
  sewer_emergency_phone: string;
  payable_to: string;
  remit_to_name: string;
  remit_to_address_line1: string;
  remit_to_address_line2: string;
  promo_notice: string;
  late_penalty_pct: Amount;
  late_fee_mode: string;
  late_fee_flat: Amount;
  late_fee_grace_days: Amount;
  tax_cert_min_balance: Amount;
  tax_cert_cutoff_month: Amount;
  tax_cert_admin_fee: Amount;
  tax_cert_county_name: string;
  gl_account_code: string;
  /** null until the city enters them */
  outside_rates: RateValues | null;
}

/** An account (row_to_account in api/app/modules/utilities/common.py). Money and readings are numbers, in dollars. */
export interface UtilityAccount {
  id: number;
  account_number: string;
  customer_name: string;
  customer_email: string;
  mailing_address_line1: string;
  mailing_address_line2: string;
  mailing_city: string;
  mailing_state: string;
  mailing_zip: string;
  paperless_only: boolean;
  service_address: string;
  billing_cycle: string;
  meter_id: string;
  last_read_date: string;
  last_read_value: number;
  previous_balance: number;
  gl_account_code: string;
  notes: string;
  status: 'active' | 'pending' | 'closed';
  parcel_id: string;
  opened_at: string | null;
  closed_at: string | null;
  transferred_from_account_id: number | null;
  tax_certified_year: number | null;
  tax_certified_at: string | null;
  created_at: string;
  updated_at: string;
  outside_city: boolean;
}

/** A utility bill in the staff ledger, from `/api/payments/bills`. */
export type UtilityBill = StaffBill;

export interface StatementBatch {
  batch_id: string;
  billing_date: string;
  bill_count: number;
  paid_count: number;
  /** Unpaid statements whose customer staff have still to email. */
  held_count: number;
  created_at: string;
  pdf_url: string;
}

export interface CsvBatchResult {
  batch_id: string;
  created_count: number;
  pdf_url: string;
  /** Each has a row, an account number and what was wrong. */
  errors: ImportError[];
  /** Rows that were billed, but not as the file said. */
  notes?: ImportError[];
  bills: StaffBill[];
  /** Account numbers the file did not find, and so created. */
  new_accounts?: string[];
}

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
export interface TaxRoll {
  year?: number;
  county_name?: string;
  min_balance?: number;
  admin_fee?: number;
  items: TaxRollEntry[];
  count: number;
  total_certified: number;
  certified_count?: number;
  certified_total?: number;
  no_parcel?: TaxRollEntry[];
}
