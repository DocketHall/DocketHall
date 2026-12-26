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


import React from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import { api, formatMoney } from '../../../core/api.js';
import { openAtCertificate } from './issuanceIssues.js';
import type { PermitDetail, ShowToast } from '../detailTypes.js';

/** Shown once every inspection of an issued permit has passed, the final one included. */
export default function CloseoutNotice({ permit, inspectionsEnabled = true, busy, setBusy, onUpdated, showToast }: {
  permit: PermitDetail; inspectionsEnabled?: boolean; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void; showToast: ShowToast;
}) {
  const escrowBalance = Number(permit.fee_summary?.escrow_held_cents || 0) / 100;
  if (!inspectionsEnabled || permit.closing_inspection_issues?.length) return null;
  const open = openAtCertificate(permit);
  return (
    <div
      className="notice success between"
    >
      <div>
        <strong>{open ? 'All Inspections Passed:' : 'All Inspections Passed — Ready for Closeout:'}</strong>{' '}
        Download the {permit.certificate_name || 'Certificate of Occupancy'} PDF or close this permit.
        {open && <strong> {open}</strong>}
        {escrowBalance > 0 && (
          <span> (Note: {formatMoney(escrowBalance)} remaining in escrow.)</span>
        )}
      </div>
      <BusyButton
        type="button"
        className="btn sm primary"
        busy={busy || (permit.requires_as_built && permit.as_built_status !== 'approved')}
        title={permit.requires_as_built && permit.as_built_status !== 'approved' ? 'Waiting on approved As-Built drawing.' : undefined}
        onClick={async () => {
          setBusy(true);
          try {
            const updated = await api<PermitDetail>(`/api/permits/${permit.id}`, {
              method: 'PATCH',
              body: JSON.stringify({ status: 'closed' }),
            });
            onUpdated(updated);
            showToast(`Closed ${permit.permit_number}`, 'ok');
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
