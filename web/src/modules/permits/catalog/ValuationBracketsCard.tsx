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

import { useWatch } from 'react-hook-form';
import { api } from '../../../core/api.js';
import DataTable from '../../../core/DataTable.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import { STANDARD_TIERED_BRACKETS } from './constants.js';
import BracketRow from './BracketRow.jsx';
import type { PortalSettingsOut } from '../../../core/apiTypes/index.js';
import type { ValuationBracket } from '../detailTypes.js';

/** Puts a new bracket above the open-ended one, which stays last. */
function withNewBracket(brackets: ValuationBracket[]) {
  const added = { max_valuation: null, base_fee: 0, excess_over: 0, rate_per_unit: 0, unit_size: 1000, round_up_fraction: true };
  const last = brackets.length - 1;
  return last >= 0 && brackets[last].max_valuation == null ? [...brackets.slice(0, last), added, brackets[last]] : [...brackets, added];
}

export default function ValuationBracketsCard({ settings, onSaved }: { settings: PortalSettingsOut; onSaved: (settings: PortalSettingsOut) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    // The request replaces every setting, so the instructions and links go with it.
    values: settings,
    send: (values, { opened }) => api<PortalSettingsOut>('/api/permits/admin/settings', { method: 'PUT', body: JSON.stringify(values), opened }),
    done: (updated) => {
      onSaved(updated);
      showToast('Valuation fee brackets saved.', 'ok');
    },
  });
  const typed = useWatch({ control: form.control, name: 'valuation_brackets' });
  const brackets = Array.isArray(typed) ? typed : [];
  const setBrackets = (next: ValuationBracket[]) => form.set('valuation_brackets', next);
  return (
    <div className="card">
      <Form of={form}>
        <div className="between section-heading">
          <div>
            <h2>Building Permit Valuation Fee Brackets</h2>
            <small className="muted">Used by the Fee Calculator on Permit Detail pages. List them from the lowest Max Valuation to the highest. Leave it blank for the last, open-ended one.</small>
          </div>
          <div className="actions">
            <button type="button" className="btn sm" onClick={() => setBrackets(STANDARD_TIERED_BRACKETS.map((b) => ({ ...b })))}>
              Load Standard Tiered Preset
            </button>
            <button type="button" className="btn sm" onClick={() => setBrackets(withNewBracket(brackets))}>
              + Add Bracket
            </button>
          </div>
        </div>
        <div className="table-scroll gap-below" role="region" aria-label="Valuation fee brackets" tabIndex={0}>
          <DataTable aria-label="Valuation fee brackets">
            <caption className="sr-only">Valuation fee brackets</caption>
            <thead>
              <tr>
                <th scope="col">Max Valuation ($)</th>
                <th scope="col">Base Fee ($)</th>
                <th scope="col">Excess Over ($)</th>
                <th scope="col">Rate / Unit ($)</th>
                <th scope="col">Unit Size ($)</th>
                <th scope="col">Round Up</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {brackets.map((b, idx) => (
                <BracketRow
                  key={idx} bracket={b} number={idx + 1}
                  onChange={(patch) => setBrackets(brackets.map((row, i) => (i === idx ? { ...row, ...patch } : row)))}
                  onRemove={() => setBrackets(brackets.filter((_, i) => i !== idx))}
                />
              ))}
            </tbody>
          </DataTable>
        </div>
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Valuation Brackets'}</BusyButton>
      </Form>
    </div>
  );
}
