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
import { allInspectionsPassed } from './inspectionResults.js';

/** The entries of "More permit actions". */
export function permitMenuItems({ permit, inspections, isManager, onDeleted, showToast }) {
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
        pushAppUrl('/app/permits-apply');
      },
    },
    {
      key: 'receipt',
      label: 'Open Receipt PDF',
      onClick: () => window.open(`/api/permits/${permit.id}/receipt`, '_blank', 'noopener,noreferrer'),
    },
    {
      key: 'co',
      label: 'Certificate of Occupancy PDF',
      hidden: !(permit.status === 'issued' || permit.status === 'closed'),
      onClick: async () => {
        const ready = allInspectionsPassed(inspections);
        let force = '';
        if (isManager && !ready) {
          if (!(await confirmAction({
            message: 'Not every inspection on this permit has passed. Issue the certificate anyway?',
            confirmLabel: 'Issue Certificate',
            danger: true,
          }))) return;
          force = '?force=true';
        }
        window.open(`/api/permits/${permit.id}/certificate-of-occupancy${force}`, '_blank', 'noopener,noreferrer');
      },
    },
    {
      key: 'delete',
      label: 'Delete Permit',
      hidden: !isManager || !onDeleted,
      onClick: async () => {
        if (!(await confirmAction({
          message: `Delete permit ${permit.permit_number}? Its documents, fees and history are deleted permanently. To keep the record, set its status to Denied or Closed instead.`,
          confirmLabel: 'Delete',
          danger: true,
        }))) return;
        try {
          await api(`/api/permits/${permit.id}`, { method: 'DELETE' });
          showToast(`Deleted ${permit.permit_number}`, 'ok');
          onDeleted(permit);
        } catch (err) {
          showToast(err.message, 'error');
        }
      },
    },
  ];
}
