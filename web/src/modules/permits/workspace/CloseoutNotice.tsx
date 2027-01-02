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


import { withTold } from '../../../core/mailStatus.js';
import { useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import { api, formatMoney } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import type { PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** What staff should know before they give out a certificate or close. */
function openAtCertificate(permit: PermitDetail) {
  const missing = permit.missing_documents || [];
  const balance = Number(permit.fee_summary?.balance_due_cents || 0);
  const conditions = permit.conditions_before_closing || [];
  return [
    ...(missing.length > 0 ? [`Missing documents: ${missing.join(', ')}.`] : []),
    ...(balance > 0 ? [`Unpaid balance: ${formatMoney(balance / 100)}.`] : []),
    ...(conditions.length > 0 ? [`Conditions not met: ${conditions.join('; ')}.`] : []),
  ].join(' ');
}

/** Shown once every inspection of an issued permit has passed, the final one included. */
export default function CloseoutNotice({ permit, inspectionsEnabled = true, onUpdated }: {
  permit: PermitDetail; inspectionsEnabled?: boolean; onUpdated: (permit: PermitDetail) => void;
}) {
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  const escrowBalance = Number(permit.fee_summary?.escrow_held_cents || 0) / 100;
  if (!inspectionsEnabled || permit.closing_inspection_issues?.length) return null;
  const open = openAtCertificate(permit);
  const unpaidCosts = permit.certificate_of_occupancy === 'costs_unpaid' ? Number(permit.fee_summary?.escrow_shortfall_due_cents || 0) : 0;
  return (
    <div
      className="notice success between"
    >
      <div>
        <strong>{open ? 'All Inspections Passed:' : 'All Inspections Passed — Ready for Closeout:'}</strong>{' '}
        {unpaidCosts > 0
          ? `The ${permit.certificate_name || 'Certificate of Occupancy'} waits until the unpaid consultant costs of ${formatMoney(unpaidCosts / 100)} are paid.`
          : `Download the ${permit.certificate_name || 'Certificate of Occupancy'} PDF or close this permit.`}
        {open && <strong> {open}</strong>}
        {escrowBalance > 0 && (
          <span> (Note: {formatMoney(escrowBalance)} remaining in escrow.)</span>
        )}
      </div>
      <BusyButton
        type="button"
        className="btn sm primary"
        busy={busy}
        onClick={async () => {
          setBusy(true);
          try {
            const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}`, {
              method: 'PATCH',
              body: JSON.stringify({ status: 'closed' }),
            });
            onUpdated(updated);
            showToast(withTold(`Closed ${permit.permit_number}`, updated), 'ok');
          } catch (err) {
            showToast((err as Error).message, 'error');
          } finally {
            setBusy(false);
          }
        }}
      >
        Mark Permit Closed
      </BusyButton>
    </div>
  );
}
