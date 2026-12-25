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
import ActionMenu from '../../../core/ActionMenu.jsx';
import { useConfirmDialog } from '../../../core/ConfirmDialog.jsx';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { allInspectionsPassed } from './inspectionResults.js';
import { permitMenuItems } from './permitMenuItems.js';

/** The permit's PDFs this person can open from the header and its menu. */
function permitPapers(permit, inspections, inspectionsEnabled) {
  const paper = (label, path) => ({
    label, title: `${label} for permit ${permit.permit_number}`, url: `/api/permits/${permit.id}/${path}`, sourceType: '', sourceId: null,
  });
  const certified = inspectionsEnabled && (permit.status === 'issued' || permit.status === 'closed')
    && (Boolean(permit.certificate_override_at) || allInspectionsPassed(inspections));
  return [
    paper('Permit summary', 'pdf'),
    paper('Receipt or fee statement', 'receipt'),
    ...(certified ? [paper('Certificate of occupancy', 'certificate-of-occupancy')] : []),
  ];
}

export default function WorkspaceHeader({
  permit, me = null, inspections, inspectionsEnabled, isManager, outstandingTags, headingRef, sendReviewOpen, setSendReviewOpen, onBack, onUpdated, onDeleted, showToast,
}) {
  const { askConfirm, confirmDialog } = useConfirmDialog();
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
        {isManager && (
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
          <RequestAccessibleVersionButton documentTitle={`permit ${permit.permit_number} PDFs`} documents={permitPapers(permit, inspections, inspectionsEnabled)} me={me} />
        )}
        <ActionMenu
          label="More permit actions"
          items={permitMenuItems({ permit, inspections, inspectionsEnabled, isManager, askConfirm, onUpdated, onDeleted, showToast })}
        />
      </div>
      {confirmDialog}
    </div>
  );
}
