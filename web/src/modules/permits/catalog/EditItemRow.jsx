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

import { api } from '../../../core/api.js';
import { centsFromInput } from '../permitFees.js';

export default function EditItemRow({ u, vm }) {
  const { useDraft, setUseDraft, showToast, setEditingUseId, onReload } = vm;
  return (
    <tr key={`u-${u.id}`} className="permit-item-editing">
      <td>
        <input
          aria-label="Item name"
          value={useDraft.name}
          onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, name: value })); }}
        />
      </td>
      <td>
        <input
          aria-label="Fee"
          placeholder="$75"
          value={useDraft.fee_amount}
          onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, fee_amount: value })); }}
          className="money-input"
        />
        <label className="stacked-label">
          Charged on submission ($)
          <input
            inputMode="decimal"
            placeholder="Category fee"
            value={useDraft.upfront_fee}
            onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, upfront_fee: value })); }}
            className="money-input"
          />
        </label>
        <label className="stacked-label">
          Refundable escrow ($)
          <input
            inputMode="decimal"
            placeholder="None"
            value={useDraft.escrow}
            onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, escrow: value })); }}
            className="money-input"
          />
        </label>
      </td>
      <td>
        <input
          aria-label="GL Code"
          placeholder="100-32100"
          value={useDraft.gl_account_code || ''}
          onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, gl_account_code: value })); }}
          className="money-input"
        />
      </td>
      <td>
        <div className="attachment-choices">
          {[
            ['requires_coi', 'COI'],
            ['requires_plans', 'Plans'],
            ['requires_survey', 'Survey'],
          ].map(([prop, lbl]) => (
            <label key={prop} className="check-label">
              <input
                type="checkbox"
                checked={Boolean(useDraft[prop])}
                onChange={(e) => { const { checked } = e.target; setUseDraft(d => ({ ...d, [prop]: checked })); }}
              />
              {lbl}
            </label>
          ))}
        </div>
      </td>
      <td>
        <div className="actions">
          <button
            type="button"
            className="btn sm primary"
            aria-label={`Save permit item ${u.name}`}
            onClick={async () => {
              if (!useDraft.name.trim()) return;
              const upfront = centsFromInput(useDraft.upfront_fee);
              const escrow = centsFromInput(useDraft.escrow);
              if (Number.isNaN(upfront) || Number.isNaN(escrow)) {
                showToast('Enter the submission charge and escrow as dollar amounts, such as 200 or 200.00', 'error');
                return;
              }
              try {
                await api(`/api/permits/admin/uses/${u.id}`, {
                  method: 'PATCH',
                  body: JSON.stringify({
                    name: useDraft.name.trim(),
                    fee_amount: useDraft.fee_amount.trim(),
                    upfront_fee_cents: upfront,
                    escrow_cents: escrow ?? 0,
                    gl_account_code: (useDraft.gl_account_code || '').trim(),
                    requires_coi: Boolean(useDraft.requires_coi),
                    requires_plans: Boolean(useDraft.requires_plans),
                    requires_survey: Boolean(useDraft.requires_survey),
                  }),
                });
                setEditingUseId(null);
                setUseDraft(null);
                await onReload();
                showToast('Permit item updated', 'ok');
              } catch (err) {
                showToast(err.message, 'error');
              }
            }}
          >
            Save
          </button>
          <button type="button" className="btn sm" aria-label={`Cancel editing ${u.name}`} onClick={() => { setEditingUseId(null); setUseDraft(null); }}>
            Cancel
          </button>
        </div>
      </td>
    </tr>
  );
}
