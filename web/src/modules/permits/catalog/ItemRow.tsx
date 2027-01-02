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

import { api, formatMoney } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import RowActions from '../../../core/RowActions.jsx';
import { openInstead } from '../../../core/useEditAddress.js';
import { counted } from '../../../core/words.js';
import type { PermitUse } from '../detailTypes.js';

function chargedText(u: PermitUse) {
  if (u.fee_formula) return u.fee_formula;
  if (u.charged_cents != null) return formatMoney(u.charged_cents / 100);
  return u.asks_value ? 'worked out from the project value' : 'nothing; staff set the fee';
}

export default function ItemRow({ u, onEdit }: { u: PermitUse; onEdit: (use: PermitUse) => void }) {
  // Only the escrow amount is asked for and collected: one written in the fee text alone is not.
  const escrowOnlyInText = !u.escrow_cents && /\$[\d,.]+[^$;()]*\bescrow\b/i.test(u.fee_note || '');
  return (
    <tr>
      <td>
        {u.name}
        {(u.custom_fields || []).length > 0 && <div className="muted help-text">{counted(u.custom_fields.length, 'question')} of its own</div>}
      </td>
      <td>
        {u.fee_text || '—'}
        <div className="muted help-text">
          Charged on submission: {chargedText(u)}
          {(u.escrow_cents ?? 0) > 0 && ` · Escrow: ${formatMoney(u.escrow_cents / 100)}`}
        </div>
        {escrowOnlyInText && (
          <div className="help-text text-warn">
            No escrow is collected: the fee note names one, but Refundable escrow is blank. Edit this item and enter the amount.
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
            onClick={() => openInstead(() => onEdit(u))}
          >
            Edit
          </button>
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Delete permit type ${u.name}`}
            onClick={async () => {
              await api(`/api/permits/admin/uses/${u.id}`, { method: 'DELETE' });
              await refresh('/api/permits');
            }}
          >
            Delete
          </button>
        </RowActions>
      </td>
    </tr>
  );
}
