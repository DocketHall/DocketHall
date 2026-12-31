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
import { useState } from 'react';
import FormError from '../../../core/FormError.jsx';
import { validationError } from '../../../core/http.js';
import { readCents } from '../../../core/money.js';
import ExtraDocumentsEditor from './ExtraDocumentsEditor.jsx';
import type { PermitUse } from '../detailTypes.js';
import type { ItemDraft, PermitCategory } from './usePermitCategory.js';

/** The row's view of the category while one of its items is being edited. */
type Editing = Omit<PermitCategory, 'useDraft' | 'setUseDraft'> & {
  useDraft: ItemDraft;
  setUseDraft: (next: null | ((draft: ItemDraft) => ItemDraft)) => void;
};

export default function EditItemRow({ u, vm }: { u: PermitUse; vm: PermitCategory }) {
  // As it was when the row was opened for editing: the list may be loaded again while somebody types.
  const [opened] = useState(() => ({
    name: u.name, fee_amount: u.fee_amount || '', fee_note: u.fee_note || '', fee_formula: u.fee_formula || '', gl_account_code: u.gl_account_code || '', extra_documents: u.extra_documents || [],
  }));
  // PermitItemsTable shows this row only while there is a draft.
  const { useDraft, setUseDraft, showToast, closeUse, onReload } = vm as Editing;
  const [saveError, setSaveError] = useState<unknown>(null);
  const fieldId = (field: string) => `permit-item-${u.id}-${field}`;
  const fields = Object.fromEntries(['name', 'fee_amount', 'fee_note', 'fee_formula', 'gl_account_code', 'upfront_fee_cents', 'escrow_cents'].map((f) => [f, fieldId(f)]));
  return (
    <tr key={`u-${u.id}`}>
      <td>
        <input
          aria-label="Item name"
          id={fieldId('name')}
          value={useDraft.name}
          onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, name: value })); }}
        />
      </td>
      <td>
        <input
          aria-label="Fee"
          id={fieldId('fee_amount')}
          placeholder="$75"
          value={useDraft.fee_amount}
          onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, fee_amount: value })); }}
          className="input-xs"
        />
        <label className="stack-sm gap-above-sm">
          Fee note
          <input
            id={fieldId('fee_note')}
            placeholder="Varies by size"
            value={useDraft.fee_note}
            onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, fee_note: value })); }}
            className="input-xs"
          />
        </label>
        <label className="stack-sm gap-above-sm">
          Charged on submission ($)
          <input
            inputMode="decimal"
            id={fieldId('upfront_fee_cents')}
            placeholder="Category fee"
            value={useDraft.upfront_fee}
            onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, upfront_fee: value })); }}
            className="input-xs"
          />
        </label>
        <label className="stack-sm gap-above-sm">
          Fee formula (used instead of that amount)
          <input
            id={fieldId('fee_formula')}
            placeholder="$50 + $8 per $1,000 of value"
            maxLength={200}
            value={useDraft.fee_formula}
            onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, fee_formula: value })); }}
          />
        </label>
        <label className="stack-sm gap-above-sm">
          Refundable escrow ($)
          <input
            inputMode="decimal"
            id={fieldId('escrow_cents')}
            placeholder="None"
            value={useDraft.escrow}
            onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, escrow: value })); }}
            className="input-xs"
          />
        </label>
      </td>
      <td>
        <input
          aria-label="GL Code"
          id={fieldId('gl_account_code')}
          placeholder="100-32100"
          value={useDraft.gl_account_code || ''}
          onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, gl_account_code: value })); }}
          className="input-xs"
        />
      </td>
      <td>
        <div className="cluster">
          {([
            ['requires_coi', 'COI'],
            ['requires_plans', 'Plans'],
            ['requires_survey', 'Survey'],
            ['gives_occupancy', 'Gives occupancy certificate'],
          ] as const).map(([prop, lbl]) => (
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
        <ExtraDocumentsEditor
          documents={useDraft.extra_documents || []}
          onChange={(extra) => setUseDraft(d => ({ ...d, extra_documents: extra }))}
        />
      </td>
      <td>
        <FormError error={saveError} fields={fields} />
        <div className="actions">
          <button
            type="button"
            className="btn sm primary"
            aria-label={`Save permit item ${u.name}`}
            onClick={async () => {
              setSaveError(null);
              const upfront = readCents(useDraft.upfront_fee);
              const escrow = readCents(useDraft.escrow);
              const wrong = [
                ...(useDraft.name.trim() ? [] : [{ loc: ['body', 'name'], msg: 'Enter a name for the item' }]),
                ...([['upfront_fee_cents', upfront], ['escrow_cents', escrow]] as const)
                  .filter(([, cents]) => Number.isNaN(cents))
                  .map(([field]) => ({ loc: ['body', String(field)], msg: 'Enter a dollar amount, such as 200 or 200.00' })),
              ];
              if (wrong.length) {
                setSaveError(validationError(wrong));
                return;
              }
              try {
                await api(`/api/permits/admin/uses/${u.id}`, {
                  method: 'PATCH',
                  opened,
                  body: JSON.stringify({
                    name: useDraft.name.trim(),
                    fee_amount: useDraft.fee_amount.trim(),
                    fee_note: useDraft.fee_note.trim(),
                    fee_formula: useDraft.fee_formula.trim(),
                    upfront_fee_cents: upfront,
                    escrow_cents: escrow ?? 0,
                    gl_account_code: (useDraft.gl_account_code || '').trim(),
                    requires_coi: Boolean(useDraft.requires_coi),
                    requires_plans: Boolean(useDraft.requires_plans),
                    requires_survey: Boolean(useDraft.requires_survey),
                    gives_occupancy: Boolean(useDraft.gives_occupancy),
                    // A row left without a name is one that was added and not used.
                    extra_documents: (useDraft.extra_documents || []).filter((d) => d.name.trim()),
                  }),
                });
                closeUse();
                await onReload();
                showToast('Permit item updated', 'ok');
              } catch (err) {
                setSaveError(err);
              }
            }}
          >
            Save
          </button>
          <button type="button" className="btn sm" aria-label={`Cancel editing ${u.name}`} onClick={closeUse}>
            Cancel
          </button>
        </div>
      </td>
    </tr>
  );
}
