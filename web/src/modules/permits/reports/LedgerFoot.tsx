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

import { formatMoney } from '../../../core/api.js';
import type { LedgerConfig } from './constants.js';
import type { LedgerReportOut } from '../../../core/apiTypes/index.js';

export default function LedgerFoot({ cfg, doliData, leadCols, totalCols }: {
  cfg: LedgerConfig; doliData: LedgerReportOut; leadCols: number; totalCols: number;
}) {
  return (
    <tfoot>
      <tr className="totals-row">
        <td colSpan={leadCols}>Totals ({doliData.rows.length} permits · {doliData.period_label})</td>
        {cfg.include_valuation && <td className="number-column">{formatMoney(doliData.totals.valuation)}</td>}
        <td className="number-column">{formatMoney(doliData.totals.city_fee)}</td>
        {cfg.include_city_fee_split && <td className="number-column">{formatMoney(doliData.totals.city_fee_75)}</td>}
        {cfg.include_plan_check && <td className="number-column">{formatMoney(doliData.totals.plan_check_fee)}</td>}
        {cfg.include_plan_check && cfg.include_plan_check_split && <td className="number-column">{formatMoney(doliData.totals.plan_check_fee_75)}</td>}
        {cfg.include_surcharge && <td className="number-column">{formatMoney(doliData.totals.surcharge)}</td>}
        {cfg.include_paid && <td className="number-column">{formatMoney(doliData.totals.paid)}</td>}
        {cfg.include_date_finaled && <td />}
      </tr>
      <tr className="grand-total-row">
        <td colSpan={totalCols}>
          Total Inspector Fees (City Fee Split + Plan Check Split): {formatMoney(doliData.totals.total_inspector_fees ?? ((doliData.totals.city_fee_75 || 0) + (doliData.totals.plan_check_fee_75 || 0)))}
        </td>
      </tr>
    </tfoot>
  );
}
