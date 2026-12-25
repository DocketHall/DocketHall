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

import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { DEFAULT_LEDGER_CFG } from './constants.js';
import type { PermitReports } from './usePermitReports.js';

export default function LedgerSettings({ ledgerCfg, editLedgerCfg, savingLedgerCfg, saveLedgerCfg, ledgerCfgError }: Pick<PermitReports, 'ledgerCfg' | 'editLedgerCfg' | 'savingLedgerCfg' | 'saveLedgerCfg' | 'ledgerCfgError'>) {
  return (
    <div className="subpanel">
      <FormError error={ledgerCfgError} />
      <div className="report-settings-fields">
        <label>
          <span>City Fee Split (0–1)</span>
          <input
            type="number"
            name="city_fee_split"
            step="0.01"
            min="0"
            max="1"
            value={ledgerCfg.city_fee_split}
            onChange={(e) => editLedgerCfg((c) => ({ ...c, city_fee_split: Number(e.target.value) }))}
          />
        </label>
        <label>
          <span>Plan Check Split (0–1)</span>
          <input
            type="number"
            name="plan_check_split"
            step="0.01"
            min="0"
            max="1"
            value={ledgerCfg.plan_check_split}
            onChange={(e) => editLedgerCfg((c) => ({ ...c, plan_check_split: Number(e.target.value) }))}
          />
        </label>
        <label>
          <span>Default Surcharge Rate</span>
          <input
            type="number"
            name="surcharge_rate"
            step="0.0001"
            min="0"
            max="0.1"
            value={ledgerCfg.surcharge_rate}
            onChange={(e) => editLedgerCfg((c) => ({ ...c, surcharge_rate: Number(e.target.value) }))}
          />
        </label>
        <label>
          <span>Minimum Surcharge ($)</span>
          <input
            type="number"
            name="min_surcharge"
            step="0.25"
            min="0"
            max="500"
            value={ledgerCfg.min_surcharge ?? 1}
            onChange={(e) => editLedgerCfg((c) => ({ ...c, min_surcharge: Number(e.target.value) }))}
          />
        </label>
      </div>
      <div className="report-settings-columns">
        {([
          ['include_contractor_license', 'License #'],
          ['include_valuation', 'Valuation'],
          ['include_city_fee_split', 'City Fee Split'],
          ['include_plan_check', 'Plan Check'],
          ['include_plan_check_split', 'Plan Check Split'],
          ['include_surcharge', 'State Surcharge'],
          ['include_paid', 'Paid'],
          ['include_date_finaled', 'Date Finaled'],
        ] as const).map(([key, label]) => (
          <label key={key}>
            <input
              type="checkbox"
              checked={Boolean(ledgerCfg[key])}
              onChange={(e) => editLedgerCfg((c) => ({ ...c, [key]: e.target.checked }))}
            />
            <span>{label}</span>
          </label>
        ))}
      </div>
      <div className="actions">
        <BusyButton
          type="button"
          className="btn sm primary"
          busy={savingLedgerCfg}
          onClick={() => saveLedgerCfg(ledgerCfg)}
        >
          {savingLedgerCfg ? 'Saving…' : 'Save Configuration'}
        </BusyButton>
        <BusyButton
          type="button"
          className="btn sm"
          busy={savingLedgerCfg}
          onClick={() => saveLedgerCfg(DEFAULT_LEDGER_CFG)}
        >
          Reset Defaults
        </BusyButton>
      </div>
    </div>
  );
}
