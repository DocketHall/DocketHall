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


import React, { useState } from 'react';
import { FINISHED_STATUSES } from '../statuses.js';
import ActionMenu from '../../../core/ActionMenu.jsx';
import { useConfirmDialog } from '../../../core/ConfirmDialog.jsx';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { permitMenuItems } from './permitMenuItems.js';
import RevocationDialog from './RevocationDialog.jsx';
import type { RevocationAction } from './RevocationDialog.jsx';
import type { Dispatch, Ref, SetStateAction } from 'react';
import type { Me, PermitDetail, ShowToast } from '../detailTypes.js';
import type { outstandingReviewTags } from '../tabs/PermitWorkflowTab.jsx';

interface WorkspaceHeaderProps {
  permit: PermitDetail;
  me?: Me | null;
  inspectionsEnabled?: boolean;
  isManager?: boolean;
  outstandingTags: ReturnType<typeof outstandingReviewTags>;
  headingRef?: Ref<HTMLHeadingElement>;
  sendReviewOpen: boolean;
  setSendReviewOpen: Dispatch<SetStateAction<boolean>>;
  onBack: () => void;
  onUpdated: (permit: PermitDetail) => void;
  onDeleted?: (permit: PermitDetail) => void;
  showToast: ShowToast;
}

/** The permit's PDFs this person can open from the header and its menu. */
function permitPapers(permit: PermitDetail, inspectionsEnabled: boolean | undefined) {
  const paper = (label: string, path: string) => ({
    label, title: `${label} for permit ${permit.permit_number}`, url: `/api/permits/${permit.id}/${path}`, sourceType: '', sourceId: null,
  });
  const certified = inspectionsEnabled && ['passed', 'override'].includes(permit.certificate_of_occupancy);
  return [
    paper('Permit summary', 'pdf'),
    paper('Receipt or fee statement', 'receipt'),
    ...(certified ? [paper(permit.certificate_name || 'Certificate of Occupancy', 'certificate-of-occupancy')] : []),
  ];
}

export default function WorkspaceHeader({
  permit, me = null, inspectionsEnabled, isManager, outstandingTags, headingRef, sendReviewOpen, setSendReviewOpen, onBack, onUpdated, onDeleted, showToast,
}: WorkspaceHeaderProps) {
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const [revocation, setRevocation] = useState<RevocationAction | null>(null);
  return (
    <div className="between gap-below">
      <div className="cluster-center">
        <button type="button" className="btn sm" onClick={onBack}><span aria-hidden="true">←</span> Back to Permits</button>
        <h1 className="flush large-text" ref={headingRef} tabIndex={-1}>{permit.permit_number} — {permit.permit_type_name}: {permit.permit_use_name}{permit.property_address ? ` at ${permit.property_address}` : ''}</h1>
        <StatusBadge status={permit.status} />
        {outstandingTags.map((t) => (
          <span
            key={t.id}
            className="badge review-tag"
            title={t.stepName}
          >
            {t.label}
          </span>
        ))}
      </div>
      <div className="actions">
        {isManager && !FINISHED_STATUSES.includes(permit.status) && (
          <button
            type="button"
            className="btn sm primary"
            aria-expanded={sendReviewOpen}
            onClick={() => setSendReviewOpen((v) => !v)}
          >
            {sendReviewOpen ? 'Close' : 'Request Review'}
          </button>
        )}
        <a className="btn sm primary" href={`/api/permits/${permit.id}/pdf`} target="_blank" rel="noreferrer">Permit PDF<span className="sr-only"> (opens in new tab)</span></a>
        {!isManager && (
          <RequestAccessibleVersionButton documentTitle={`permit ${permit.permit_number} PDFs`} documents={permitPapers(permit, inspectionsEnabled)} me={me} />
        )}
        <ActionMenu
          label="More permit actions"
          items={permitMenuItems({ permit, inspectionsEnabled, isManager, askConfirm, onUpdated, onDeleted, onRevocation: setRevocation, showToast })}
        />
      </div>
      {confirmDialog}
      {revocation && (
        <RevocationDialog action={revocation} permit={permit} onClose={() => setRevocation(null)} onUpdated={onUpdated} showToast={showToast} />
      )}
    </div>
  );
}
