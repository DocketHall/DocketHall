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

import React, { useEffect, useState } from 'react';
import { AttachmentRetry } from '../modules/complaints/EvidenceUpload.jsx';
import { useOrdinancePresets } from '../modules/complaints/useOrdinancePresets.js';
import ServiceRequestForm from './complaints/ServiceRequestForm.jsx';
import ComplaintForm from './complaints/ComplaintForm.jsx';
import ComplaintLog from './complaints/ComplaintLog.jsx';
import { useServiceRequest } from './complaints/useServiceRequest.js';
import { useComplaintFiling } from './complaints/useComplaintFiling.js';
import { useComplaintLog } from './complaints/useComplaintLog.js';

// /complaints/report and /complaints/request are the two forms; anything else names a complaint.
const VIEW_OF_SLUG = { report: 'file', request: '311' };

function ComplaintViews({ features, subView, showView }) {
  return (
    <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
      <p className="muted" style={{ margin: 0 }}>
        Ask the city to fix something, or report a possible code violation. Both are free and need no account.
      </p>
      <div className="actions">
        {features.work_orders !== false && (
          <button type="button" aria-pressed={subView === '311'} className={`category-chip${subView === '311' ? ' active' : ''}`} onClick={() => showView('311', 'request')}>
            Request a City Service (311)
          </button>
        )}
        <button type="button" aria-pressed={subView === 'file'} className={`category-chip${subView === 'file' ? ' active' : ''}`} onClick={() => showView('file', 'report')}>
          File a Code Complaint
        </button>
        <button type="button" aria-pressed={subView === 'log'} className={`category-chip${subView === 'log' ? ' active' : ''}`} onClick={() => showView('log', '')}>
          Complaint Log Book
        </button>
      </div>
    </div>
  );
}

export default function ComplaintsPublicTab({ me, onRequireAuth, features = /** @type {Record<string, boolean>} */ ({}), initialItemId = '', onItemChange }) {
  const presets = useOrdinancePresets();
  const [subView, setSubView] = useState(VIEW_OF_SLUG[initialItemId] || 'log'); // 'log' | 'file' | '311'
  useEffect(() => { setSubView(VIEW_OF_SLUG[initialItemId] || 'log'); }, [initialItemId]);
  const recordSlug = VIEW_OF_SLUG[initialItemId] ? '' : initialItemId;
  const showView = (view, slug) => {
    setSubView(view);
    onItemChange?.(slug);
  };
  const service = useServiceRequest(me);
  const state = useComplaintLog(recordSlug);
  const filing = useComplaintFiling(me, state.log.reload);
  const { pending, setPending, submitting, retryAttachments, finishFiling } = filing;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <ComplaintViews features={features} subView={subView} showView={showView} />

      {features.work_orders !== false && subView === '311' ? (
        <ServiceRequestForm service={service} />
      ) : subView === 'file' && pending ? (
        <AttachmentRetry
          complaint={pending.complaint}
          failed={pending.failed}
          busy={submitting}
          onRetry={retryAttachments}
          onReplace={(list) => setPending((p) => ({ ...p, files: list.length ? list : p.failed.map((x) => x.file) }))}
          onFinish={() => finishFiling(pending.complaint)}
          headingRef={undefined}
        />
      ) : subView === 'file' ? (
        <ComplaintForm me={me} onRequireAuth={onRequireAuth} filing={filing} presets={presets} />
      ) : (
        <ComplaintLog state={state} onItemChange={onItemChange} />
      )}
    </div>
  );
}
