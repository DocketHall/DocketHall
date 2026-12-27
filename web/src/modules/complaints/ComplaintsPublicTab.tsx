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
import { AttachmentRetry } from './EvidenceUpload.jsx';
import { useOrdinancePresets } from './useOrdinancePresets.js';
import ServiceRequestForm from './public/ServiceRequestForm.jsx';
import ComplaintForm from './public/ComplaintForm.jsx';
import ComplaintLog from './public/ComplaintLog.jsx';
import { useServiceRequest } from './public/useServiceRequest.js';
import { useComplaintFiling } from './public/useComplaintFiling.js';
import { useComplaintLog } from './public/useComplaintLog.js';
import type { Resident } from './types.js';
import type { RequireAuth } from './public/ComplaintForm.jsx';

// /complaints/request and /complaints/report are the two forms and /complaints/log is the log book. Anything else names
// a complaint in the log book, or a service request by its WO- number. Nothing at all opens the first button.
const VIEW_OF_SLUG: Record<string, string> = { report: 'file', request: '311', log: 'log' };
const isRequestNumber = (slug: string) => /^WO-/i.test(slug);
const viewOfSlug = (slug: string) => VIEW_OF_SLUG[slug] || (isRequestNumber(slug) ? '311' : slug && 'log');

function ComplaintViews({ features, subView, showView }: {
  features: Record<string, boolean>;
  subView: string;
  showView: (view: string, slug: string) => void;
}) {
  return (
    <div className="card cluster-between">
      <p className="muted flush">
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
        <button type="button" aria-pressed={subView === 'log'} className={`category-chip${subView === 'log' ? ' active' : ''}`} onClick={() => showView('log', 'log')}>
          Complaint Log Book
        </button>
      </div>
    </div>
  );
}

export interface ComplaintsPublicTabProps {
  me?: Resident | null;
  onRequireAuth?: RequireAuth;
  features?: Record<string, boolean>;
  initialItemId?: string;
  onItemChange?: (slug: string) => void;
}

export default function ComplaintsPublicTab({ me, onRequireAuth, features = {}, initialItemId = '', onItemChange }: ComplaintsPublicTabProps) {
  const presets = useOrdinancePresets();
  const [picked, setPicked] = useState(() => viewOfSlug(initialItemId)); // '' | 'log' | 'file' | '311'
  useEffect(() => { setPicked(viewOfSlug(initialItemId)); }, [initialItemId]);
  const takesRequests = features.work_orders !== false;
  const first = takesRequests ? '311' : 'file';
  const subView = !picked || (picked === '311' && !takesRequests) ? first : picked;
  const recordSlug = VIEW_OF_SLUG[initialItemId] || isRequestNumber(initialItemId) ? '' : initialItemId;
  // Closing a complaint leaves the reader in the log book.
  const showRecord = (slug: string) => onItemChange?.(slug || 'log');
  const showView = (view: string, slug: string) => {
    setPicked(view);
    onItemChange?.(slug);
  };
  const service = useServiceRequest(me, isRequestNumber(initialItemId) ? initialItemId : '');
  const state = useComplaintLog(recordSlug);
  const filing = useComplaintFiling(me, () => state.log.reload());
  const { pending, setPending, submitting, retryAttachments, finishFiling } = filing;

  return (
    <div className="stack-lg">
      <ComplaintViews features={features} subView={subView} showView={showView} />

      {subView === '311' ? (
        <ServiceRequestForm service={service} me={me} />
      ) : subView === 'file' && pending ? (
        <AttachmentRetry
          complaint={pending.complaint}
          failed={pending.failed}
          busy={submitting}
          onRetry={retryAttachments}
          onReplace={(list) => setPending((p) => ({ ...p!, files: list.length ? list : p!.failed.map((x) => x.file) }))}
          onFinish={() => finishFiling(pending.complaint)}
        />
      ) : subView === 'file' ? (
        <ComplaintForm me={me} onRequireAuth={onRequireAuth} filing={filing} presets={presets} />
      ) : (
        <ComplaintLog state={state} onItemChange={showRecord} />
      )}
    </div>
  );
}
