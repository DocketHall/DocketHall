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

import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import DataTable from '../../../core/DataTable.jsx';
import FormError from '../../../core/FormError.jsx';
import { STANDARD_TIERED_BRACKETS } from './constants.js';
import BracketRow from './BracketRow.jsx';
import type { CatalogAdmin } from './useCatalogAdmin.js';
import type { ValuationBracket } from '../detailTypes.js';

/** Puts a new bracket above the open-ended one, which stays last. */
function withNewBracket(brackets: ValuationBracket[]) {
  const added = { max_valuation: null, base_fee: 0, excess_over: 0, rate_per_unit: 0, unit_size: 1000, round_up_fraction: true };
  const last = brackets.length - 1;
  return last >= 0 && brackets[last].max_valuation == null ? [...brackets.slice(0, last), added, brackets[last]] : [...brackets, added];
}

export default function ValuationBracketsCard({ vm }: { vm: CatalogAdmin }) {
  const { handleSaveBrackets, settingsError, settings, setSettings } = vm;
  return (
    <div className="card">
      <form onSubmit={handleSaveBrackets}>
        <FormError error={settingsError} />
        <div className="between section-heading">
          <div>
            <h2>Building Permit Valuation Fee Brackets</h2>
            <small className="muted">Used by the Fee Calculator on Permit Detail pages. List them from the lowest Max Valuation to the highest. Leave it blank for the last, open-ended one.</small>
          </div>
          <div className="actions">
            <button
              type="button"
              className="btn sm"
              onClick={async () => {
                const count = (settings.valuation_brackets || []).length;
                if (count && !(await confirmAction({ message: `Replace the ${count} bracket(s) below with the standard preset?`, confirmLabel: 'Replace Brackets', danger: true }))) return;
                setSettings(s => ({ ...s, valuation_brackets: STANDARD_TIERED_BRACKETS.map(b => ({ ...b })) }));
              }}
            >
              Load Standard Tiered Preset
            </button>
            <button
              type="button"
              className="btn sm"
              onClick={() => setSettings(s => ({
                ...s,
                valuation_brackets: withNewBracket(Array.isArray(s.valuation_brackets) ? s.valuation_brackets : []),
              }))}
            >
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
              {(Array.isArray(settings.valuation_brackets) ? settings.valuation_brackets : []).map((b, idx) => (
                <BracketRow key={idx} b={b} idx={idx} setSettings={setSettings} />
              ))}
            </tbody>
          </DataTable>
        </div>
        <button type="submit" className="btn primary">Save Valuation Brackets</button>
      </form>
    </div>
  );
}
