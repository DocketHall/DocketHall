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
import { handleTabListKeyDown } from './a11y.js';
import PdfExportChecklist from './PdfExportChecklist.jsx';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';
import { usePageTitle } from './pageTitle.js';
import AuditTab from './pdfAccessibility/AuditTab.jsx';
import ExemptDialog from './pdfAccessibility/ExemptDialog.jsx';
import PreviewDialog from './pdfAccessibility/PreviewDialog.jsx';
import RequestsTab from './pdfAccessibility/RequestsTab.jsx';
import SettingsTab from './pdfAccessibility/SettingsTab.jsx';
import UploadTab from './pdfAccessibility/UploadTab.jsx';
import { useAudit } from './pdfAccessibility/useAudit.js';
import { useAuditActions } from './pdfAccessibility/useAuditActions.js';
import { useCompanionReview, usePreviewState } from './pdfAccessibility/useCompanionReview.js';
import { usePolicySettings } from './pdfAccessibility/usePolicySettings.js';
import { useRequests } from './pdfAccessibility/useRequests.js';
import { useUploadActions, useUploadState } from './pdfAccessibility/useUpload.js';

const TABS = ['audit', 'upload', 'requests', 'settings'];
const TAB_TITLES = { audit: 'PDF Audit', upload: 'Check an Uploaded PDF', requests: 'Accessibility Requests', settings: 'Policy & SLA' };
const TAB_LABELS = {
  audit: 'Site-Wide PDF Audit & Remediation',
  upload: 'Check & Remediate Uploaded PDF',
  requests: 'Accessibility Requests',
  settings: 'Policy & SLA',
};

/** The page's data and actions. The order of these hooks is the order their effects run in. */
function usePdfAccessibility(tab) {
  const showToast = useToast();
  const [warnings, setWarnings] = useState([]);
  const upload = useUploadState();
  const preview = usePreviewState();
  const audit = useAudit(setWarnings);
  const { loadAudit } = audit;
  const requests = useRequests({ loadAudit, showToast });
  const settings = usePolicySettings({ setWarnings, showToast });
  const { loadRequests } = requests;
  const { loadSettings } = settings;

  useEffect(() => {
    if (tab === 'requests') loadRequests();
    if (tab === 'settings') loadSettings();
  }, [tab, loadRequests, loadSettings]);

  const auditActions = useAuditActions({ loadAudit, showToast });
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

export default function PdfAccessibilityPage() {
  const [tab, setTab] = useUrlTab('pdf-accessibility', TABS, 'audit');
  usePageTitle(TAB_TITLES[tab]);
  const { warnings, audit, upload, requests, settings, preview } = usePdfAccessibility(tab);
  const openRequests = audit.auditSummary?.open_requests;

  return (
    <section id="section-pdf-accessibility">
      <h1>PDF Accessibility</h1>
      <p className="muted" style={{ marginTop: '-.25rem', marginBottom: '.9rem' }}>
        Audit stored PDFs for WCAG 2.1 AA / PDF/UA compliance, triage active vs. archived reference documents, review Accessible HTML companions with human QA sign-off, and track remediation requests.
      </p>

      <div className="tabs" role="tablist" aria-label="PDF accessibility sections" onKeyDown={handleTabListKeyDown}>
        {TABS.map((key) => (
          <button key={key} role="tab" aria-selected={tab === key} tabIndex={tab === key ? 0 : -1} type="button" className={`btn sm${tab === key ? ' active' : ''}`} onClick={() => setTab(key)}>
            {TAB_LABELS[key]}{key === 'requests' && (openRequests ? ` (${openRequests})` : '')}
          </button>
        ))}
      </div>

      <PdfExportChecklist />

      {warnings.length > 0 && (
        <div className="card" role="status">
          <strong>Needs your attention</strong>
          <ul style={{ margin: '.3rem 0 0 1.2rem' }}>
            {warnings.map((w) => <li key={w}>{w}</li>)}
          </ul>
        </div>
      )}

      {tab === 'audit' && <AuditTab {...audit} />}
      {tab === 'upload' && <UploadTab {...upload} />}
      {tab === 'requests' && <RequestsTab {...requests} />}
      {tab === 'settings' && <SettingsTab {...settings} />}

      {audit.exemptModal && <ExemptDialog {...audit} />}
      {preview.htmlPreview && <PreviewDialog {...preview} />}
    </section>
  );
}
