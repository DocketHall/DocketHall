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

export const fmtMoney = (cents: number | string | null | undefined) =>
  `$${((Number(cents) || 0) / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export type LedgerConfig = typeof DEFAULT_LEDGER_CFG;

export const DEFAULT_LEDGER_CFG = {
  city_fee_split: 0.75,
  plan_check_split: 0.75,
  surcharge_rate: 0.0005,
  min_surcharge: 1.0,
  include_contractor_license: false,
  include_valuation: true,
  include_city_fee_split: true,
  include_plan_check: true,
  include_plan_check_split: true,
  include_surcharge: true,
  include_paid: true,
  include_date_finaled: true,
};
