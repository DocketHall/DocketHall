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

import type { LedgerConfig } from './constants.js';

export default function LedgerHead({ cfg }: { cfg: LedgerConfig }) {
  return (
    <thead>
      <tr>
        <th scope="col">Permit #</th>
        <th scope="col">Permit Type</th>
        <th scope="col">Name</th>
        {cfg.include_contractor_license && <th scope="col">License #</th>}
        <th scope="col">Project Address</th>
        <th scope="col">Date Issued</th>
        {cfg.include_valuation && <th scope="col" className="number-column">Valuation</th>}
        <th scope="col" className="number-column">City Fee</th>
        {cfg.include_city_fee_split && <th scope="col" className="number-column">{Number((cfg.city_fee_split * 100).toFixed(2))}%</th>}
        {cfg.include_plan_check && <th scope="col" className="number-column">Plan Ck.</th>}
        {cfg.include_plan_check && cfg.include_plan_check_split && <th scope="col" className="number-column">{Number((cfg.plan_check_split * 100).toFixed(2))}%</th>}
        {cfg.include_surcharge && <th scope="col" className="number-column">Surcharge</th>}
        {cfg.include_paid && <th scope="col" className="mark-column">Paid</th>}
        {cfg.include_date_finaled && <th scope="col">Date Finaled</th>}
      </tr>
    </thead>
  );
}
