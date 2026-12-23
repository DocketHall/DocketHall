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
import StatusBadge from '../../../core/StatusBadge.jsx';
import { permitMenuItems } from './permitMenuItems.js';

export default function WorkspaceHeader({
  permit, inspections, isManager, outstandingTags, headingRef, sendReviewOpen, setSendReviewOpen, onBack, onDeleted, showToast,
}) {
  return (
    <div className="between" style={{ marginBottom: '.75rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem', flexWrap: 'wrap' }}>
        <button type="button" className="btn sm" onClick={onBack}><span aria-hidden="true">←</span> Back to Permits</button>
        <h1 ref={headingRef} tabIndex={-1} style={{ margin: 0, fontSize: '1.5em' }}>{permit.permit_number} — {permit.permit_type_name}: {permit.permit_use_name}{permit.property_address ? ` at ${permit.property_address}` : ''}</h1>
        <StatusBadge status={permit.status} />
        {outstandingTags.map((t) => (
          <span
            key={t.id}
            className="badge"
            style={{ background: '#dbeafe', color: '#1e40af', fontWeight: 600 }}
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
        <ActionMenu
          label="More permit actions"
          items={permitMenuItems({ permit, inspections, isManager, onDeleted, showToast })}
        />
      </div>
    </div>
  );
}
