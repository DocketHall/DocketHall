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

import { api, formatDateOnly } from '../../core/api.js';
import { holdFocus } from '../../core/holdFocus.js';
import SelectThenApply from '../../core/SelectThenApply.jsx';
import Tag from '../../core/Tag.jsx';
import { useToast } from '../../core/toast.jsx';
import type { ClaimOut, SpendingApprovalDetailOut, SpendingApprovalOut } from '../../core/apiTypes/index.js';

interface ClaimRowProps {
  claim: ClaimOut;
  /** The open ones, for staff who may count a claim toward one. */
  approvals: SpendingApprovalOut[];
  onCounted: () => void;
}

/** How well an approval fits a claim: the vendor says more than the account. */
function fit(claim: ClaimOut, approval: SpendingApprovalOut) {
  const sameVendor = approval.vendor.trim().toLowerCase() === claim.vendor.trim().toLowerCase();
  const sameAccount = claim.accounts.some((a) => a.code === approval.account_code.trim());
  return 2 * Number(sameVendor) + Number(sameAccount);
}

export default function ClaimRow({ claim, approvals, onCounted }: ClaimRowProps) {
  const showToast = useToast();
  const choices = [...approvals].sort((a, b) => fit(claim, b) - fit(claim, a));
  const mayCount = choices.length > 0 && claim.may_count;

  async function count(approvalId: string, select: HTMLSelectElement | null) {
    const restore = holdFocus(select);
    try {
      const approval = await api<SpendingApprovalDetailOut>(`/api/spending/claims/${claim.id}/count`, {
        method: 'POST', body: JSON.stringify({ approval_id: Number(approvalId) }),
      });
      showToast(`Claim ${claim.number} counts toward “${approval.purpose}”`, 'ok');
      onCounted();
      restore();
    } catch (err) {
      // What a failed request throws is an Error.
      showToast((err as Error).message, 'error');
    }
  }

  return (
    <tr>
      <td className="nowrap">{formatDateOnly(claim.claimed_on)}</td>
      <td>{claim.number}{claim.check_number && <div className="muted small-text">Check {claim.check_number}</div>}</td>
      <td>
        {claim.vendor}
        <div className="muted small-text">{claim.description}</div>
        {claim.voided && <Tag>Voided</Tag>}
        {!claim.approved && <Tag tone="warn">Not marked approved</Tag>}
        {claim.alike.length > 0 && <div className="small-text"><Tag tone="warn">Entered twice?</Tag> Same vendor and amount as claim {claim.alike.join(', ')}</div>}
      </td>
      <td>{claim.amount}</td>
      <td className="small-text">{claim.accounts.map((a, index) => <div key={index} className="nowrap">{a.code}{claim.accounts.length > 1 && `: ${a.amount}`}</div>)}</td>
      <td>
        {claim.approval_id && <a href={`/app/spending/${claim.approval_id}`}>{claim.approval_purpose}</a>}
        {mayCount && (
          <SelectThenApply className="btn sm fit-width" label={`Approval for claim ${claim.number}`} action="Count" data-focus-group="claim-count" onApply={count}>
            <option value="">Count toward…</option>
            {choices.map((a) => <option key={a.id} value={a.id}>{[a.code, a.purpose].filter(Boolean).join(' ')} ({a.vendor})</option>)}
          </SelectThenApply>
        )}
      </td>
    </tr>
  );
}
