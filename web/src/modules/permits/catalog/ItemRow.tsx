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

import { moneyText } from '../../../core/money.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api, formatMoney } from '../../../core/api.js';
import { upfrontFeeCents } from '../permitFees.js';
import RowActions from '../../../core/RowActions.jsx';
import type { PermitUse } from '../detailTypes.js';
import type { PermitCategory } from './usePermitCategory.js';

export default function ItemRow({ u, vm }: { u: PermitUse; vm: PermitCategory }) {
  const { permitType, setEditingUseId, setUseDraft, onReload } = vm;
  // Only the escrow amount is asked for and collected: one written in the fee text alone is not.
  const escrowOnlyInText = !u.escrow_cents && /\$[\d,.]+[^$;()]*\bescrow\b/i.test(u.fee_amount || '');
  return (
    <tr key={`u-${u.id}`}>
      <td>{u.name}</td>
      <td>
        {moneyText(u.fee_amount) || '—'}
        <div className="muted help-text">
          Charged on submission: {upfrontFeeCents(permitType, u) == null ? 'nothing; staff set the fee' : formatMoney(upfrontFeeCents(permitType, u)! / 100)}
          {(u.escrow_cents ?? 0) > 0 && ` · Escrow: ${formatMoney(u.escrow_cents! / 100)}`}
        </div>
        {escrowOnlyInText && (
          <div className="help-text text-warn">
            No escrow is collected: the fee text names one, but Refundable escrow is blank. Edit this item and enter the amount.
          </div>
        )}
      </td>
      <td>{u.gl_account_code ? <code>{u.gl_account_code}</code> : '—'}</td>
      <td className="muted">
        {[u.requires_coi && 'COI', u.requires_plans && 'Plans', u.requires_survey && 'Survey', ...(u.extra_documents || []).map((d) => d.name), u.gives_occupancy && 'Occupancy certificate'].filter(Boolean).join(', ') || 'None'}
      </td>
      <td>
        <RowActions label={`More actions for permit type ${u.name}`}>
          <button
            type="button"
            className="btn sm"
            aria-label={`Edit permit type ${u.name}`}
            onClick={() => {
              setEditingUseId(u.id);
              setUseDraft({
                name: u.name || '',
                fee_amount: u.fee_amount || '',
                upfront_fee: u.upfront_fee_cents != null ? (u.upfront_fee_cents / 100).toFixed(2) : '',
                escrow: u.escrow_cents ? (u.escrow_cents / 100).toFixed(2) : '',
                gl_account_code: u.gl_account_code || '',
                requires_coi: Boolean(u.requires_coi),
                requires_plans: Boolean(u.requires_plans),
                requires_survey: Boolean(u.requires_survey),
                gives_occupancy: Boolean(u.gives_occupancy),
                extra_documents: u.extra_documents || [],
              });
            }}
          >
            Edit
          </button>
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Delete permit type ${u.name}`}
            onClick={async () => {
              if (!(await confirmAction({ message: `Delete "${u.name}" from the catalog?`, confirmLabel: 'Delete', danger: true }))) return;
              await api(`/api/permits/admin/uses/${u.id}`, { method: 'DELETE' });
              await onReload();
            }}
          >
            Delete
          </button>
        </RowActions>
      </td>
    </tr>
  );
}
