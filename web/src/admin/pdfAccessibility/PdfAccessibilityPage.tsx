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
import { handleTabListKeyDown } from '../../core/a11y.js';
import PdfExportChecklist from '../../core/PdfExportChecklist.jsx';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import { usePageTitle } from '../../core/pageTitle.js';
import AuditTab from './AuditTab.jsx';
import ExemptDialog from './ExemptDialog.jsx';
import PreviewDialog from './PreviewDialog.jsx';
import RequestsTab from './RequestsTab.jsx';
import ReviewDialog from './ReviewDialog.jsx';
import SettingsTab from './SettingsTab.jsx';
import UploadTab from './UploadTab.jsx';
import { useAudit } from './useAudit.js';
import { useAuditActions } from './useAuditActions.js';
import { useCompanionReview, usePreviewState } from './useCompanionReview.js';
import { usePolicySettings } from './usePolicySettings.js';
import { useRequests } from './useRequests.js';
import { useUploadActions, useUploadState } from './useUpload.js';
import type { PreviewState } from './types.js';

const TABS = ['audit', 'upload', 'requests', 'settings'];
// Checking and fixing stored files, and the policy, need permission to manage city settings
const AGENDA_STAFF_TABS = ['requests', 'upload'];
const OTHER_STAFF_TABS = ['upload'];
const TAB_TITLES: Record<string, string> = { audit: 'Stored Files', upload: 'Check an Uploaded PDF', requests: 'Accessibility Requests', settings: 'Policy & SLA' };
const TAB_LABELS: Record<string, string> = {
  audit: 'Stored Files',
  upload: 'Check a File',
  requests: 'Accessibility Requests',
  settings: 'Policy & SLA',
};

/** The page's data and actions. The order of these hooks is the order their effects run in. */
function usePdfAccessibility(tab: string, canManageSettings: boolean) {
  const showToast = useToast();
  const [warnings, setWarnings] = useState<string[]>([]);
  const upload = useUploadState();
  // useCompanionReview.js is still JavaScript, where a useState(null) reads as a value that is only ever null.
  const preview = usePreviewState() as unknown as PreviewState;
  const audit = useAudit(setWarnings, canManageSettings);
  const { loadAudit, auditItems } = audit;
  const requests = useRequests({ loadAudit, showToast });
  const settings = usePolicySettings({ setWarnings, showToast });
  const { loadRequests } = requests;
  const { loadSettings } = settings;

  useEffect(() => {
    if (tab === 'requests') loadRequests();
    if (tab === 'settings') loadSettings();
  }, [tab, loadRequests, loadSettings]);

  const auditActions = useAuditActions({ loadAudit, auditItems, showToast });
  const review = useCompanionReview(preview, { loadAudit, showToast });
  const uploadActions = useUploadActions(upload, { preview, showToast });

  return {
    warnings,
    audit: { ...audit, ...auditActions, openStoredHtml: review.openStoredHtml },
    upload: { ...upload, ...uploadActions },
    requests,
    settings,
    preview: { ...preview, ...review, uploadBlobUrl: upload.uploadBlobUrl },
  };
}

interface PdfAccessibilityPageProps {
  canManageSettings?: boolean;
  canAnswerRequests?: boolean;
}

export default function PdfAccessibilityPage({ canManageSettings = false, canAnswerRequests = canManageSettings }: PdfAccessibilityPageProps) {
  const staffTabs = canAnswerRequests ? AGENDA_STAFF_TABS : OTHER_STAFF_TABS;
  const tabs = canManageSettings ? TABS : staffTabs;
  const [tab, setTab] = useUrlTab('pdf-accessibility', tabs, tabs[0]);
  usePageTitle(TAB_TITLES[tab]);
  const { warnings, audit, upload, requests, settings, preview } = usePdfAccessibility(tab, canManageSettings);
  const openRequests = audit.auditSummary?.open_requests;

  return (
    <section id="section-pdf-accessibility">
      <h1>PDF Accessibility</h1>
      <p className="muted gap-below flush-top">
        Find files that people using screen readers may not be able to read, and publish web versions of them. Automatic checks find some problems. They cannot prove that a file is accessible.
      </p>

      <div className="tabs" role="tablist" aria-label="PDF accessibility sections" onKeyDown={handleTabListKeyDown}>
        {tabs.map((key) => (
          <button key={key} id={`pdf-tab-${key}`} role="tab" aria-controls={tab === key ? 'pdf-tab-panel' : undefined} aria-selected={tab === key} tabIndex={tab === key ? 0 : -1} type="button" className={`btn sm${tab === key ? ' active' : ''}`} onClick={() => setTab(key)}>
            {TAB_LABELS[key]}{key === 'requests' && (openRequests ? ` (${openRequests})` : '')}
          </button>
        ))}
      </div>

      <PdfExportChecklist />

      {warnings.length > 0 && (
        <div className="card" role="status">
          <strong>Needs your attention</strong>
          <ul className="note-list">
            {warnings.map((w) => <li key={w}>{w}</li>)}
          </ul>
        </div>
      )}

      <div role="tabpanel" id="pdf-tab-panel" aria-labelledby={`pdf-tab-${tab}`}>
        {tab === 'audit' && <AuditTab {...audit} />}
        {tab === 'upload' && <UploadTab {...upload} />}
        {tab === 'requests' && <RequestsTab {...requests} />}
        {tab === 'settings' && <SettingsTab {...settings} />}
      </div>

      {audit.exemptModal && <ExemptDialog {...audit} />}
      {audit.reviewItem && <ReviewDialog {...audit} />}
      {preview.htmlPreview && <PreviewDialog {...preview} htmlPreview={preview.htmlPreview} />}
    </section>
  );
}
