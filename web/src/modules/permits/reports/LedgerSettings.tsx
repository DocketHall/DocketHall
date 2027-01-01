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
import Form from '../../../core/Form.jsx';
import { DEFAULT_LEDGER_CFG } from './constants.js';
import type { LedgerConfig } from './constants.js';
import type { AppForm } from '../../../core/form.js';

export default function LedgerSettings({ form }: { form: AppForm<LedgerConfig> }) {
  const putStandardBack = () => {
    Object.entries(DEFAULT_LEDGER_CFG).forEach(([name, value]) => form.set(name as keyof LedgerConfig, value));
    void form.submit();
  };
  return (
    <Form of={form} noValidate className="subpanel">
      <div className="report-settings-fields">
        <label>
          <span>City Fee Split (0–1)</span>
          <input
            type="number"
            step="0.01"
            min="0"
            max="1"
            {...form.register('city_fee_split', { setValueAs: Number })}
          />
        </label>
        <label>
          <span>Plan Check Split (0–1)</span>
          <input
            type="number"
            step="0.01"
            min="0"
            max="1"
            {...form.register('plan_check_split', { setValueAs: Number })}
          />
        </label>
        <label>
          <span>Default Surcharge Rate</span>
          <input
            type="number"
            step="0.0001"
            min="0"
            max="0.1"
            {...form.register('surcharge_rate', { setValueAs: Number })}
          />
        </label>
        <label>
          <span>Minimum Surcharge ($)</span>
          <input
            type="number"
            step="0.25"
            min="0"
            max="500"
            {...form.register('min_surcharge', { setValueAs: Number })}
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
            <input type="checkbox" {...form.register(key)} />
            <span>{label}</span>
          </label>
        ))}
      </div>
      <div className="actions">
        <BusyButton
          type="submit"
          className="btn sm primary"
          busy={form.busy}
        >
          {form.busy ? 'Saving…' : 'Save Configuration'}
        </BusyButton>
        <BusyButton
          type="button"
          className="btn sm"
          busy={form.busy}
          onClick={putStandardBack}
        >
          Reset Defaults
        </BusyButton>
      </div>
    </Form>
  );
}
