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
import type { BillPayload } from '../../core/types.js';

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

export interface UtilityAccount {
  id: number;
  account_number: string;
  customer_name: string;
  customer_email?: string;
  service_address?: string;
  parcel_id?: string;
  meter_id?: string;
  status?: string;
  outside_city?: boolean;
  previous_balance?: number | string;
  last_read_value?: number | string;
}

export interface UtilityBill extends BillPayload {
  account_number?: string;
  service_address?: string;
  mail_status?: string;
}

export interface StatementBatch {
  batch_id: string;
  billing_date?: string;
  bill_count: number;
  paid_count: number;
  pdf_url?: string;
}

export interface CsvBatchResult {
  batch_id: string;
  created_count: number;
  pdf_url?: string;
  errors?: ImportError[];
}

export interface TaxRollEntry {
  account_id: number;
  account_number: string;
  customer_name: string;
  parcel_id?: string;
  service_address?: string;
  status?: string;
  utility_balance?: number;
  admin_fee?: number;
  total_certified?: number;
}

export interface TaxRoll {
  items: TaxRollEntry[];
  count: number;
  total_certified: number;
  certified_count?: number;
  certified_total?: number;
  no_parcel?: TaxRollEntry[];
}
