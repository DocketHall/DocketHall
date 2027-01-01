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


import type { NavigateFunction } from 'react-router';
import { withTold } from '../../../core/mailStatus.js';
import { api, PERMIT_PREFILL_STORAGE_KEY } from '../../../core/api.js';
import { REVOCABLE_STATUSES } from '../statuses.js';
import type { PermitDetail, ShowToast } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** The entries of "More permit actions". */
export function permitMenuItems({ permit, inspectionsEnabled = true, isManager, onUpdated, onDeleted, showToast, navigate }: {
  permit: PermitDetail;
  inspectionsEnabled?: boolean;
  isManager?: boolean;
  onUpdated: (permit: PermitDetail) => void;
  onDeleted?: (permit: PermitDetail) => void;
  showToast: ShowToast;
  navigate: NavigateFunction;
}) {
  /** The server asks first. */
  const change = async (action: 'revoke' | 'reinstate' | 'withdraw', done: string) => {
    try {
      const updated = await api<PermitDetail>(`/api/permits/${permit.id}/${action}`, { method: 'POST' });
      showToast(withTold(`${done} ${permit.permit_number}`, updated), 'ok');
      onUpdated(updated);
    } catch (err) {
      showToast((err as Error).message, 'error');
    }
  };
  return [
    {
      key: 'followup',
      label: '+ Create Follow-Up Permit',
      onClick: () => {
        try {
          sessionStorage.setItem(PERMIT_PREFILL_STORAGE_KEY, JSON.stringify({
            project_name: permit.project_name || `${permit.property_address || permit.permit_number} Project`,
            property_address: permit.property_address || '',
            parcel_id: permit.parcel_id || '',
            owner_name: permit.owner_name || '',
            applicant_name: permit.applicant_name || '',
            applicant_email: permit.applicant_email || '',
            applicant_phone: permit.applicant_phone || '',
            prerequisite_permit_id: permit.id,
          }));
        } catch {}
        void navigate(isManager ? '/app/permits-review/new' : '/app/permits-apply');
      },
    },
    {
      key: 'receipt',
      label: 'Open Receipt or Fee Statement PDF',
      onClick: () => window.open(`/api/permits/${permit.id}/receipt`, '_blank', 'noopener,noreferrer'),
    },
    {
      key: 'co',
      label: permit.certificate_name === 'Certificate of Completion' ? 'Certificate of Completion PDF' : 'Certificate of Occupancy PDF',
      // Without a pass or a reason given, only a manager can get it, by giving the reason. Nobody can while consultant costs are unpaid.
      hidden: !inspectionsEnabled || ['', 'costs_unpaid'].includes(permit.certificate_of_occupancy || '') || (!isManager && permit.certificate_of_occupancy === 'needs_reason'),
      onClick: async () => {
        if (permit.certificate_of_occupancy === 'needs_reason') {
          try {
            onUpdated(await api<PermitDetailOut>(`/api/permits/${permit.id}/certificate-of-occupancy`, { method: 'POST' }));
          } catch (err) {
            showToast((err as Error).message, 'error');
            return;
          }
        }
        window.open(`/api/permits/${permit.id}/certificate-of-occupancy`, '_blank', 'noopener,noreferrer');
      },
    },
    {
      key: 'withdraw',
      label: 'Withdraw Application',
      hidden: !permit.can_withdraw,
      onClick: () => change('withdraw', 'Withdrew'),
    },
    {
      key: 'revoke',
      label: 'Revoke Permit',
      hidden: !isManager || permit.purchased || !REVOCABLE_STATUSES.includes(permit.status),
      onClick: () => change('revoke', 'Revoked'),
    },
    {
      key: 'reinstate',
      label: 'Reinstate Permit',
      hidden: !isManager || permit.status !== 'revoked' || !permit.revoked_from_status,
      onClick: () => change('reinstate', 'Reinstated'),
    },
    {
      key: 'delete',
      label: 'Delete Permit',
      hidden: !isManager || !onDeleted,
      onClick: async () => {
        try {
          await api(`/api/permits/${permit.id}`, { method: 'DELETE' });
          showToast(`Deleted ${permit.permit_number}`, 'ok');
          onDeleted?.(permit); // the entry is hidden without it
        } catch (err) {
          showToast((err as Error).message, 'error');
        }
      },
    },
  ];
}
