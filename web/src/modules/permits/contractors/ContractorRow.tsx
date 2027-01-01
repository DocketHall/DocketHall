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
import Tag from '../../../core/Tag.jsx';
import { useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import { api, formatDateOnly } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { refresh } from '../../../core/loaded.js';
import RowActions from '../../../core/RowActions.jsx';
import ContractorDocs from './ContractorDocs.jsx';
import LinkedPermitsRow from './LinkedPermitsRow.jsx';
import type { Contractor } from '../detailTypes.js';
import type { ContractorOut, ContractorPermitOut } from '../../../core/apiTypes/index.js';

interface ContractorRowProps {
  c: Contractor;
  onEdit: (contractor: Contractor) => void;
  showsPermits: boolean;
  /** Undefined until they are loaded. */
  permits: ContractorPermitOut[] | undefined;
  onTogglePermits: () => void;
}

export default function ContractorRow({ c, onEdit, showsPermits, permits, onTogglePermits }: ContractorRowProps) {
  const showToast = useToast();
  const [approving, setApproving] = useState(false);
  const name = c.business_name || c.license_number;
  const approve = async () => {
    setApproving(true);
    try {
      const approved = await api<ContractorOut>(`/api/permits/contractors/${c.id}`, { method: 'PATCH', body: JSON.stringify({ status: 'active' }) });
      showToast(withTold(`${name} approved`, approved), 'ok');
      await refresh('/api/permits/contractors');
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setApproving(false);
    }
  };
  return (
    <>
    <tr>
      <td>
        <div><code>{c.license_number}</code> <strong>{c.business_name}</strong></div>
        {(c.contact_name || c.phone || c.email) && (
          <div className="muted small-text">
            {[c.contact_name, c.phone, c.email].filter(Boolean).join(' · ')}
          </div>
        )}
      </td>
      <td><Tag>{c.license_type}</Tag></td>
      <td className="small-text">
        <div>License Exp: {formatDateOnly(c.license_expires_at, '—')}</div>
        <div>COI Exp: {formatDateOnly(c.insurance_expires_at, '—')} {c.insurance_carrier ? `(${c.insurance_carrier})` : ''}</div>
              <ContractorDocs c={c} inputPrefix="contractor-coi" />
        {c.bond_expires_at && <div>Bond Exp: {formatDateOnly(c.bond_expires_at)} {c.bond_amount ? `(${c.bond_amount})` : ''}</div>}
      </td>
      <td>
        {c.status === 'pending' && (
          <div className="cluster-center gap-below-sm">
            <Tag tone="warn">Pending approval</Tag>
            <BusyButton type="button" className="btn sm primary" busy={approving} aria-label={`Approve ${name}`} aria-describedby={`approve-hint-${c.id}`} onClick={approve}>
              Approve
            </BusyButton>
            <span id={`approve-hint-${c.id}`} className="muted fine-print">
              Check the documents first, and that the person who registered works for this contractor. Approving emails the contractor.
            </span>
          </div>
        )}
        {c.compliant ? (
          <Tag tone="ok">{c.expiring_soon ? 'Compliant (Expiring Soon)' : 'Compliant'}</Tag>
        ) : (
          <div>
            <Tag tone="danger">Blocked</Tag>
            <div className="help-text text-error">
              {c.compliance_issues.join('; ')}
            </div>
          </div>
        )}
      </td>
      <td>
        <RowActions label={`More actions for contractor ${c.business_name || c.license_number}`}>
          <button
            type="button"
            className="btn sm"
            aria-expanded={showsPermits}
            aria-label={showsPermits ? `Hide Permits for ${c.business_name || c.license_number}` : `Permits for ${c.business_name || c.license_number}`}
            onClick={onTogglePermits}
          >
            {showsPermits ? 'Hide Permits' : 'Permits'}
          </button>
          <button
            type="button"
            className="btn sm"
            aria-label={`Edit contractor ${c.business_name || c.license_number}`}
            onClick={() => onEdit(c)}
          >
            Edit
          </button>
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Delete contractor ${c.business_name || c.license_number}`}
            onClick={async () => {
              await api(`/api/permits/contractors/${c.id}`, { method: 'DELETE' });
              await refresh('/api/permits/contractors');
            }}
          >
            Delete
          </button>
        </RowActions>
      </td>
    </tr>
        {showsPermits && <LinkedPermitsRow c={c} permits={permits} />}
      </>
  );
}
