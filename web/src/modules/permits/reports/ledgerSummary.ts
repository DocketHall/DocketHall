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

import { formatMoney } from '../../../core/money.js';
import type { LedgerConfig } from './constants.js';

/** The sentence ending that names the columns the configured ledger carries. */
export function ledgerSummary(activeCfg: LedgerConfig) {
const parts: string[] = [];
if (activeCfg.include_valuation) parts.push('valuation');
parts.push(activeCfg.include_city_fee_split ? `city fee (${Number((activeCfg.city_fee_split * 100).toFixed(2))}% split)` : 'city fee');
if (activeCfg.include_plan_check) {
  parts.push(activeCfg.include_plan_check_split ? `plan check (${Number((activeCfg.plan_check_split * 100).toFixed(2))}% split)` : 'plan check');
}
if (activeCfg.include_surcharge) parts.push(`state surcharge (${activeCfg.surcharge_rate}, min ${formatMoney(activeCfg.min_surcharge ?? 1)})`);
if (activeCfg.include_paid) parts.push('paid status');
if (activeCfg.include_date_finaled) parts.push('date finaled');
return parts.length ? ` with ${parts.join(', ')}.` : '.';
}
