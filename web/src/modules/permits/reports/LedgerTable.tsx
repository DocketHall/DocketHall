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

import DataTable from '../../../core/DataTable.jsx';
import LedgerHead from './LedgerHead.jsx';
import LedgerRow from './LedgerRow.jsx';
import LedgerFoot from './LedgerFoot.jsx';
import type { LedgerConfig } from './constants.js';
import type { LedgerReport } from './usePermitReports.js';

export default function LedgerTable({ doliData, ledgerCfg }: { doliData: LedgerReport; ledgerCfg: LedgerConfig }) {
  const cfg = doliData.config || ledgerCfg;
  const leadCols = cfg.include_contractor_license ? 6 : 5;
  const totalCols = leadCols
    + (cfg.include_valuation ? 1 : 0)
    + 1
    + (cfg.include_city_fee_split ? 1 : 0)
    + (cfg.include_plan_check ? 1 + (cfg.include_plan_check_split ? 1 : 0) : 0)
    + (cfg.include_surcharge ? 1 : 0)
    + (cfg.include_paid ? 1 : 0)
    + (cfg.include_date_finaled ? 1 : 0);
  return (
    <div role="region" aria-label="Building Inspector Permit and Fee Report" tabIndex={0} className="table-scroll">
      <DataTable aria-label="Building Inspector Permit and Fee Report" className="table ledger-table">
        <LedgerHead cfg={cfg} />
        <tbody>
          {doliData.rows.map((r) => (
            <LedgerRow key={r.permit_number} r={r} cfg={cfg} />
          ))}
        </tbody>
        <LedgerFoot cfg={cfg} doliData={doliData} leadCols={leadCols} totalCols={totalCols} />
      </DataTable>
    </div>
  );
}
