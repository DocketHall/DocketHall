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
import { api, PERMIT_PREFILL_STORAGE_KEY } from '../../../core/api.js';
import { pushAppUrl } from '../../../core/useUrlTab.js';
import { openAtCertificate } from './issuanceIssues.js';
import type { RevocationAction } from './RevocationDialog.jsx';
import type { PermitDetail, ShowToast } from '../detailTypes.js';

/** The server's REVOCABLE_PERMIT_STATUSES. */
const REVOCABLE_STATUSES: string[] = ['approved', 'issued'];

/** The entries of "More permit actions". */
export function permitMenuItems({ permit, inspectionsEnabled = true, isManager, askConfirm, onUpdated, onDeleted, onRevocation, showToast }: {
  permit: PermitDetail;
  inspectionsEnabled?: boolean;
  isManager?: boolean;
  askConfirm: (options: { title: string; message: string; promptLabel: string; confirmLabel: string; danger: boolean }) => Promise<unknown>;
  onUpdated: (permit: PermitDetail) => void;
  onDeleted?: (permit: PermitDetail) => void;
  onRevocation: (action: RevocationAction) => void;
  showToast: ShowToast;
}) {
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
        pushAppUrl(isManager ? '/app/permits-review/new' : '/app/permits-apply');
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
      // Without a pass or a reason given, only a manager can get it, by giving the reason.
      hidden: !inspectionsEnabled || !permit.certificate_of_occupancy || (!isManager && permit.certificate_of_occupancy === 'needs_reason'),
      onClick: async () => {
        const open = isManager ? openAtCertificate(permit) : '';
        if (permit.certificate_of_occupancy === 'needs_reason') {
          const reason = await askConfirm({
            title: 'Issue the certificate anyway?',
            message: `Not every inspection on this permit has passed. The certificate will say so, and your name and reason are kept in the audit log.${open ? ` ${open}` : ''}`,
            promptLabel: 'Reason for issuing it',
            confirmLabel: 'Issue Certificate',
            danger: true,
          });
          if (typeof reason !== 'string') return;
          if (!reason.trim()) {
            showToast('Enter a reason to issue the certificate.', 'error');
            return;
          }
          try {
            onUpdated(await api<PermitDetail>(`/api/permits/${permit.id}/certificate-of-occupancy`, {
              method: 'POST', body: JSON.stringify({ reason: reason.trim() }),
            }));
          } catch (err) {
            showToast((err as Error).message, 'error');
            return;
          }
        } else if (open && !(await confirmAction({ message: `Open the certificate? ${open}`, confirmLabel: 'Open Certificate' }))) {
          return;
        }
        window.open(`/api/permits/${permit.id}/certificate-of-occupancy`, '_blank', 'noopener,noreferrer');
      },
    },
    {
      key: 'revoke',
      label: 'Revoke Permit',
      hidden: !isManager || permit.purchased || !REVOCABLE_STATUSES.includes(permit.status),
      onClick: () => onRevocation('revoke'),
    },
    {
      key: 'reinstate',
      label: 'Reinstate Permit',
      hidden: !isManager || permit.status !== 'revoked' || !permit.revoked_from_status,
      onClick: () => onRevocation('reinstate'),
    },
    {
      key: 'delete',
      label: 'Delete Permit',
      hidden: !isManager || !onDeleted,
      onClick: async () => {
        if (!(await confirmAction({
          message: `Delete permit ${permit.permit_number}? Its documents, fees and history are deleted permanently. To keep the record, set its status to Withdrawn or Closed instead. A permit with money on record cannot be deleted.`,
          confirmLabel: 'Delete',
          danger: true,
        }))) return;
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
