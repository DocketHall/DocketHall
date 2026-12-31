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

import { formatDateOnly, formatMoney } from '../../../core/api.js';
import type { LedgerConfig } from './constants.js';
import type { LedgerRowOut } from '../../../core/apiTypes/index.js';

export default function LedgerRow({ r, cfg }: { r: LedgerRowOut; cfg: LedgerConfig }) {
  return (
    <tr key={r.permit_number}>
      <td><code>{r.permit_number}</code></td>
      <td>{r.permit_type}</td>
      <td>{r.name}</td>
      {cfg.include_contractor_license && <td>{r.contractor_license || '—'}</td>}
      <td>{r.project_address}</td>
      <td>{formatDateOnly(r.date_issued, '—')}</td>
      {cfg.include_valuation && <td className="number-column">{r.valuation > 0 ? `${formatMoney(r.valuation)}` : 'N/A'}</td>}
      <td className="number-column">{formatMoney(r.city_fee)}</td>
      {cfg.include_city_fee_split && <td className="number-column">{formatMoney(r.city_fee_75)}</td>}
      {cfg.include_plan_check && <td className="number-column">{formatMoney(r.plan_check_fee)}</td>}
      {cfg.include_plan_check && cfg.include_plan_check_split && <td className="number-column">{formatMoney(r.plan_check_fee_75)}</td>}
      {cfg.include_surcharge && <td className="number-column">{formatMoney(r.surcharge)}</td>}
      {cfg.include_paid && <td className="mark-column">{r.paid_mark}</td>}
      {cfg.include_date_finaled && <td>{formatDateOnly(r.date_finaled, '')}</td>}
    </tr>
  );
}
