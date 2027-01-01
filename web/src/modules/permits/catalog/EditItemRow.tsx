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
import { refresh } from '../../../core/loaded.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { useAppForm } from '../../../core/form.js';
import { validationError } from '../../../core/http.js';
import { centsToAmount, readCents } from '../../../core/money.js';
import ExtraDocumentsEditor from './ExtraDocumentsEditor.jsx';
import type { PermitUse, ShowToast } from '../detailTypes.js';

/** An item as its row is being edited, with money as typed. */
const formOf = (use: PermitUse) => ({
  name: use.name || '',
  fee_amount: use.fee_amount || '',
  fee_note: use.fee_note || '',
  fee_formula: use.fee_formula || '',
  upfront_fee: use.upfront_fee_cents != null ? centsToAmount(use.upfront_fee_cents) : '',
  escrow: use.escrow_cents ? centsToAmount(use.escrow_cents) : '',
  gl_account_code: use.gl_account_code || '',
  requires_coi: Boolean(use.requires_coi),
  requires_plans: Boolean(use.requires_plans),
  requires_survey: Boolean(use.requires_survey),
  gives_occupancy: Boolean(use.gives_occupancy),
  extra_documents: use.extra_documents || [],
});

function payloadOf({ upfront_fee, escrow, ...values }: ReturnType<typeof formOf>) {
  const upfront = readCents(upfront_fee);
  const held = readCents(escrow);
  const wrong = [
    ...(values.name.trim() ? [] : [{ loc: ['body', 'name'], msg: 'Enter a name for the item' }]),
    ...([['upfront_fee_cents', upfront], ['escrow_cents', held]] as const)
      .filter(([, cents]) => Number.isNaN(cents))
      .map(([field]) => ({ loc: ['body', String(field)], msg: 'Enter a dollar amount, such as 200 or 200.00' })),
  ];
  if (wrong.length) throw validationError(wrong);
  return {
    ...values,
    name: values.name.trim(),
    fee_amount: values.fee_amount.trim(),
    fee_note: values.fee_note.trim(),
    fee_formula: values.fee_formula.trim(),
    gl_account_code: values.gl_account_code.trim(),
    upfront_fee_cents: upfront,
    escrow_cents: held ?? 0,
    // A row left without a name is one that was added and not used.
    extra_documents: values.extra_documents.filter((d) => d.name.trim()),
  };
}

export default function EditItemRow({ use, showToast, onClose }: { use: PermitUse; showToast: ShowToast; onClose: () => void }) {
  const form = useAppForm({
    values: formOf(use),
    send: async (values, { opened }) => {
      const { name, fee_amount, fee_note, fee_formula, gl_account_code, extra_documents } = opened;
      await api(`/api/permits/admin/uses/${use.id}`, {
        method: 'PATCH', opened: { name, fee_amount, fee_note, fee_formula, gl_account_code, extra_documents }, body: JSON.stringify(payloadOf(values)),
      });
    },
    done: async () => {
      onClose();
      await refresh('/api/permits');
      showToast('Permit item updated', 'ok');
    },
  });
  const documents = useWatch({ control: form.control, name: 'extra_documents' });
  const fieldId = (field: string) => `permit-item-${use.id}-${field}`;
  const fields = Object.fromEntries(['name', 'fee_amount', 'fee_note', 'fee_formula', 'gl_account_code', 'upfront_fee_cents', 'escrow_cents'].map((f) => [f, fieldId(f)]));
  return (
    <tr>
      <td>
        <input
          aria-label="Item name"
          id={fieldId('name')}
          {...form.register('name')}
        />
      </td>
      <td>
        <input
          aria-label="Fee"
          id={fieldId('fee_amount')}
          placeholder="$75"
          {...form.register('fee_amount')}
          className="input-xs"
        />
        <label className="stack-sm gap-above-sm">
          Fee note
          <input
            id={fieldId('fee_note')}
            placeholder="Varies by size"
            {...form.register('fee_note')}
            className="input-xs"
          />
        </label>
        <label className="stack-sm gap-above-sm">
          Charged on submission ($)
          <input
            inputMode="decimal"
            id={fieldId('upfront_fee_cents')}
            placeholder="Category fee"
            {...form.register('upfront_fee')}
            className="input-xs"
          />
        </label>
        <label className="stack-sm gap-above-sm">
          Fee formula (used instead of that amount)
          <input
            id={fieldId('fee_formula')}
            placeholder="$50 + $8 per $1,000 of value"
            maxLength={200}
            {...form.register('fee_formula')}
          />
        </label>
        <label className="stack-sm gap-above-sm">
          Refundable escrow ($)
          <input
            inputMode="decimal"
            id={fieldId('escrow_cents')}
            placeholder="None"
            {...form.register('escrow')}
            className="input-xs"
          />
        </label>
      </td>
      <td>
        <input
          aria-label="GL Code"
          id={fieldId('gl_account_code')}
          placeholder="100-32100"
          {...form.register('gl_account_code')}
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
                {...form.register(prop)}
              />
              {lbl}
            </label>
          ))}
        </div>
        <ExtraDocumentsEditor
          documents={documents}
          onChange={(next) => form.set('extra_documents', next)}
        />
      </td>
      <td>
        <FormError error={form.error} fields={fields} />
        <div className="actions">
          <BusyButton className="btn sm primary" aria-label={`Save permit item ${use.name}`} busy={form.busy} onClick={() => form.submit()}>Save</BusyButton>
          <button type="button" className="btn sm" aria-label={`Cancel editing ${use.name}`} onClick={onClose}>
            Cancel
          </button>
        </div>
      </td>
    </tr>
  );
}
