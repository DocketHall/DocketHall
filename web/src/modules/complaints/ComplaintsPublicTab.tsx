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

import FilterChips from '../../core/FilterChips.jsx';
import React, { useEffect, useState } from 'react';
import { AttachmentRetry } from './EvidenceUpload.jsx';
import { refresh } from '../../core/loaded.js';
import { useOrdinancePresets } from './useOrdinancePresets.js';
import ServiceRequestForm, { ServiceRequestTracker } from './public/ServiceRequestForm.jsx';
import ComplaintForm from './public/ComplaintForm.jsx';
import ComplaintLog from './public/ComplaintLog.jsx';
import { useRequestLookup, useServiceRequest } from './public/useServiceRequest.js';
import { useComplaintFiling } from './public/useComplaintFiling.js';
import { useComplaintLog } from './public/useComplaintLog.js';
import type { Resident } from './types.js';
import type { RequireAuth } from './public/ComplaintForm.jsx';

// /complaints/request and /complaints/report are the two forms and /complaints/log is the log book. Anything else names
// a complaint in the log book, or a service request by its WO- number. Nothing at all opens the first button.
const VIEW_OF_SLUG: Record<string, string> = { report: 'file', request: '311', log: 'log' };
const isRequestNumber = (slug: string) => /^WO-/i.test(slug);
const viewOfSlug = (slug: string) => VIEW_OF_SLUG[slug] || (isRequestNumber(slug) ? '311' : slug && 'log');

/** Every view is at an address below this one, so moving between them loses no typing. */
const PAGE = '/complaints';
const VIEW_ADDRESSES: Record<string, string> = { 311: 'request', file: 'report', log: 'log' };

function ComplaintViews({ features, subView, showView }: {
  features: Record<string, boolean>;
  subView: string;
  showView: (view: string, slug: string) => void;
}) {
  const choices = [
    ...(features.work_orders !== false ? [{ id: '311', label: 'Request a City Service (311)' }] : []),
    { id: 'file', label: 'File a Code Complaint' },
    { id: 'log', label: 'Complaint Log Book' },
  ];
  return (
    <div className="card cluster-between">
      <p className="muted flush">
        Ask the city to fix something, or report a possible code violation. Both are free and need no account.
      </p>
      <FilterChips label="What you want to do" choices={choices} value={subView} onChange={(id) => showView(id, VIEW_ADDRESSES[id])} />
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
  const ordinances = useOrdinancePresets();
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
  const linkedNumber = isRequestNumber(initialItemId) ? initialItemId : '';
  const lookup = useRequestLookup(linkedNumber);
  const request = useServiceRequest(me, PAGE, (number) => {
    // The number is ready to check.
    lookup.setNumber(number);
    lookup.setFound(null);
  });
  const state = useComplaintLog(recordSlug);
  const filing = useComplaintFiling(me, () => { void refresh('/api/complaints'); }, { within: PAGE });
  const { pending } = filing;

  return (
    <div className="stack-lg">
      <ComplaintViews features={features} subView={subView} showView={showView} />

      {subView === '311' ? (
        <>
          <ServiceRequestForm form={request.form} sent={request.sent} me={me} />
          <ServiceRequestTracker lookup={lookup} linkedNumber={linkedNumber} />
        </>
      ) : subView === 'file' && pending ? (
        <AttachmentRetry
          complaint={pending.complaint}
          failed={pending.failed}
          busy={filing.retrying}
          onRetry={filing.retry}
          onReplace={filing.replaceFiles}
          onFinish={filing.finish}
        />
      ) : subView === 'file' ? (
        <ComplaintForm me={me} onRequireAuth={onRequireAuth} form={filing.form} filed={filing.filed} ordinances={ordinances} />
      ) : (
        <ComplaintLog state={state} onItemChange={showRecord} />
      )}
    </div>
  );
}
