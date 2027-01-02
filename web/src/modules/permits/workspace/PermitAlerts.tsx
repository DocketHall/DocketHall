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
import { useFeature } from '../../../core/features.js';
import { NOT_ISSUED_STATUSES } from '../statuses.js';
import type { PermitDetail } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';

/** Staff see the missing documents in the Next step panel, with everything else that is in the way. A draft has no such panel. */
const inNextStep = (permit: PermitDetail, isManager?: boolean) => isManager && permit.status !== 'draft';

/** For a category that warns staff about a contractor who is not registered. Where one is required, the permit is held instead. */
function ContractorAlert({ permit }: { permit: PermitDetail }) {
  const contractorsOn = useFeature('permits', 'contractors');
  const wanted = permit.contractor_registration === 'warn' && permit.contractor_standing === 'not_registered';
  if (!contractorsOn || !wanted || !NOT_ISSUED_STATUSES.includes(permit.status)) return null;
  return (
    <div className="notice warning">
      <strong>Contractor not registered:</strong> {permit.contractor_name || permit.contractor_license || 'No contractor is named'}. You can still issue this permit.
    </div>
  );
}

/** Why it was revoked, documents and approvals of other agencies still owed, and permits that must be approved first. */
export default function PermitAlerts({ permit, tab, setTab, isManager }: {
  permit: PermitDetail; tab: string; setTab: (tab: string) => void; isManager?: boolean;
}) {
  return (
    <>
      {permit.status === 'revoked' && (
        <div className="notice warning">
          <strong>This permit is revoked.</strong>
          {permit.revocation_reason && <span className="keep-lines"> Reason: {permit.revocation_reason}</span>}
        </div>
      )}

      {(permit.missing_documents || []).length > 0 && NOT_ISSUED_STATUSES.includes(permit.status) && !inNextStep(permit, isManager) && (
        <div className="between notice warning">
          <span><strong>Missing documents:</strong> {permit.missing_documents.join(', ')}
            {permit.payment_status === 'paid' && permit.status !== 'draft' && '. The payment was received, but the permit is not issued until city staff have these.'}
          </span>
          {tab !== 'documents' && <button type="button" className="btn sm" onClick={() => setTab('documents')}>Go to Documents</button>}
        </div>
      )}

      {(permit.outstanding_agencies || []).length > 0 && NOT_ISSUED_STATUSES.includes(permit.status) && !inNextStep(permit, isManager) && (
        <div className="between notice warning">
          <span><strong>Waiting for other agencies:</strong> {permit.outstanding_agencies.join(', ')}. The permit is not issued until the city has their approval.</span>
          {tab !== 'approvals' && <button type="button" className="btn sm" onClick={() => setTab('approvals')}>Go to Approvals &amp; Conditions</button>}
        </div>
      )}

      {isManager && <ContractorAlert permit={permit} />}

      {(permit.unmet_prerequisites || []).length > 0 && (
        <div
          role="alert"
          className="notice warning"
        >
          <strong>Prerequisite Permit Pending:</strong>{' '}
          {permit.unmet_prerequisites.map((p) => `${p.permit_number} (${p.permit_type_name} — ${inWords('permit_status', p.status)})`).join(', ')}.
          {' '}This permit depends on prerequisite approval before final issuance.
        </div>
      )}
    </>
  );
}
