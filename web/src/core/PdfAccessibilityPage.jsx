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

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { handleTabListKeyDown } from './a11y.js';
import { api } from './api.js';
import { confirmAction } from './ConfirmDialog.jsx';
import ModalDialog from './ModalDialog.jsx';
import PdfExportChecklist from './PdfExportChecklist.jsx';
import { safeHttpUrl } from './safeUrl.js';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';

const TABS = ['audit', 'upload', 'requests', 'settings'];
const TOKEN_RE = /(\$\d[\d,]*(?:\.\d{2})?|\b\d{1,2}\/\d{1,2}\/\d{2,4}\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}\b)/gi;

function summaryBadge(summary, score) {
  const cls = summary === 'Compliant' ? 'active' : (summary === 'Needs Attention' ? 'draft' : 'disabled');
  return <span className={`badge ${cls}`}>{summary} ({score}%)</span>;
}

function triageBadge(status) {
  if (status === 'archived_exempt') return <span className="badge draft">Archived ref</span>;
  if (status === 'archive_candidate') return <span className="badge draft">Archive cand.</span>;
  return <span className="badge active">Active</span>;
}

function extractRiskTokens(text) {
  const matches = String(text || '').match(TOKEN_RE) || [];
  return Array.from(new Set(matches.map((m) => m.trim()))).slice(0, 18);
}

const EMPTY_CHECKLIST = {
  numbers_dates_checked: false,
  headings_tables_order_checked: false,
  alt_text_checked: false,
  visual_keyboard_checked: false,
  review_note: '',
};

const SUMMED_COUNTS = [
  'total', 'scanned', 'compliant', 'needs_attention', 'non_compliant',
  'active_needing_attention', 'companions_approved', 'companions_stale', 'archived_exempt',
];

/** Add one more page of audit results to the totals shown so far. */
function addSummaries(prev, next) {
  if (!prev) return next;
  const out = { ...next };
  for (const k of SUMMED_COUNTS) out[k] = (prev[k] || 0) + (next[k] || 0);
  out.average_score = out.total
    ? Math.round(((prev.average_score || 0) * (prev.total || 0) + (next.average_score || 0) * (next.total || 0)) / out.total)
    : next.average_score;
  return out;
}

/** A saved companion in the shape the preview dialog shows. */
function savedPreview(companion) {
  return {
    saved: true,
    title: companion.title,
    page_count: companion.source_page_count,
    used_ocr: companion.used_ocr,
    html: companion.html_content,
  };
}

function htmlToText(html) {
  const doc = new DOMParser().parseFromString(String(html || ''), 'text/html');
  return Array.from(doc.body.querySelectorAll('h1,h2,h3,h4,h5,h6,p,li,th,td,caption')).map((el) => el.textContent).join(' ')
    || doc.body.textContent;
}

export default function PdfAccessibilityPage() {
  const showToast = useToast();
  const [tab, setTab] = useUrlTab('pdf-accessibility', TABS, 'audit');

  // Site-wide audit state
  const [moduleFilter, setModuleFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [triageFilter, setTriageFilter] = useState('all');
  const [loadingAudit, setLoadingAudit] = useState(true);
  const [auditErr, setAuditErr] = useState('');
  const [auditSummary, setAuditSummary] = useState(null);
  const [auditItems, setAuditItems] = useState([]);
  const [remediatingKey, setRemediatingKey] = useState('');
  const [triageBusyKey, setTriageBusyKey] = useState('');

  // Exempt justification dialog
  const [exemptModal, setExemptModal] = useState(null);
  const [exemptReason, setExemptReason] = useState('');

  // Accessible HTML preview modal
  const [htmlPreview, setHtmlPreview] = useState(null);
  const [previewTarget, setPreviewTarget] = useState(null);
  const [companion, setCompanion] = useState(null);
  const [companionBusy, setCompanionBusy] = useState(false);
  const [splitView, setSplitView] = useState(false);
  const [uploadBlobUrl, setUploadBlobUrl] = useState('');
  const [checklist, setChecklist] = useState(EMPTY_CHECKLIST);

  // Ad-hoc upload remediation state
  const fileRef = useRef(null);
  const [uploadTitle, setUploadTitle] = useState('');
  const [uploadLang, setUploadLang] = useState('');
  const [uploadOcr, setUploadOcr] = useState(true);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadCheck, setUploadCheck] = useState(null);
  const [uploadChecking, setUploadChecking] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);

  // Remediation requests state
  const [requests, setRequests] = useState([]);
  const [requestsErr, setRequestsErr] = useState('');
  const [loadingReqs, setLoadingReqs] = useState(false);
  const [reqNoteById, setReqNoteById] = useState({});

  // Policy settings state
  const [policy, setPolicy] = useState(null); // null until loaded, so an unread policy is never saved over
  const [settingsErr, setSettingsErr] = useState('');
  const [slaDays, setSlaDays] = useState(5);
  const [settingsBusy, setSettingsBusy] = useState(false);

  useEffect(() => () => {
    if (uploadBlobUrl) URL.revokeObjectURL(uploadBlobUrl);
  }, [uploadBlobUrl]);

  const auditSeqRef = useRef(0);
  const loadAudit = useCallback(async (offset = 0) => {
    const seq = ++auditSeqRef.current;
    setLoadingAudit(true);
    setAuditErr('');
    try {
      const qs = new URLSearchParams({ module: moduleFilter, status: statusFilter, triage: triageFilter });
      if (offset) qs.set('offset', String(offset));
      const res = await api(`/api/pdf/audit?${qs.toString()}`);
      if (seq !== auditSeqRef.current) return;
      setAuditSummary((prev) => (offset ? addSummaries(prev, res.summary || {}) : (res.summary || null)));
      setAuditItems((prev) => {
        if (!offset) return res.items || [];
        const seen = new Set(prev.map((it) => `${it.source_type}:${it.source_id}`));
        return [...prev, ...(res.items || []).filter((it) => !seen.has(`${it.source_type}:${it.source_id}`))];
      });
    } catch (err) {
      if (seq === auditSeqRef.current) setAuditErr(err.message || 'Failed to run PDF accessibility audit');
    } finally {
      if (seq === auditSeqRef.current) setLoadingAudit(false);
    }
  }, [moduleFilter, statusFilter, triageFilter]);

  const loadRequests = useCallback(async () => {
    setLoadingReqs(true);
    try {
      const res = await api('/api/pdf/remediation-requests');
      setRequests(res.items || []);
      setRequestsErr('');
    } catch (err) {
      setRequestsErr(err.message || 'Failed to load accessibility requests');
    } finally {
      setLoadingReqs(false);
    }
  }, []);

  const loadSettings = useCallback(async () => {
    try {
      const res = await api('/api/pdf/settings');
      setPolicy(res.publish_policy || 'strict');
      setSlaDays(Number(res.remediation_sla_days || 5));
      setSettingsErr('');
    } catch (err) {
      setSettingsErr(err.message || 'The policy settings could not be loaded.');
    }
  }, []);

  useEffect(() => {
    loadAudit();
  }, [loadAudit]);

  useEffect(() => {
    if (tab === 'requests') loadRequests();
    if (tab === 'settings') loadSettings();
  }, [tab, loadRequests, loadSettings]);

  const riskTokens = useMemo(() => {
    if (!htmlPreview) return [];
    if (htmlPreview.saved) return extractRiskTokens(htmlToText(htmlPreview.html));
    return extractRiskTokens((htmlPreview.pages || []).map((p) => (p.paragraphs || []).join(' ')).join(' '));
  }, [htmlPreview]);

  const checklistReady = (
    checklist.numbers_dates_checked
    && checklist.headings_tables_order_checked
    && checklist.alt_text_checked
  );

  async function updateTriage(item, nextStatus, reason = '') {
    const rowKey = `${item.source_type}:${item.source_id}`;
    setTriageBusyKey(rowKey);
    try {
      await api(`/api/pdf/triage/${item.source_type}/${item.source_id}`, {
        method: 'PUT',
        body: JSON.stringify({
          triage_status: nextStatus,
          exempt_reason: reason,
        }),
      });
      showToast(`Updated triage status for "${item.title}" to ${nextStatus}`, 'ok');
      setExemptModal(null);
      setExemptReason('');
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Failed to update triage status', 'error');
    } finally {
      setTriageBusyKey('');
    }
  }

  function handleTriageSelect(item, nextStatus) {
    if (nextStatus === 'archived_exempt') {
      setExemptReason(item.exempt_reason || '');
      setExemptModal(item);
      return;
    }
    updateTriage(item, nextStatus, '');
  }

  async function remediateStored(item) {
    const rowKey = `${item.source_type}:${item.source_id}`;
    setRemediatingKey(rowKey);
    try {
      const res = await api('/api/pdf/audit/remediate', {
        method: 'POST',
        body: JSON.stringify({
          source_type: item.source_type,
          source_id: item.source_id,
          title: item.title,
          run_ocr: true,
        }),
      });
      const scopeLabel = res.remediation_scope === 'metadata_ocr_only' ? ' — metadata & OCR only (still untagged)' : '';
      showToast(
        `Updated "${item.title}": ${res.before?.score ?? 0}% → ${res.after?.score ?? 0}%${scopeLabel}`,
        res.remediation_scope === 'metadata_ocr_only' ? 'info' : 'ok'
      );
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Remediation failed', 'error');
    } finally {
      setRemediatingKey('');
    }
  }

  async function convertStoredPdf(item) {
    setCompanionBusy(true);
    try {
      setHtmlPreview(await api(`/api/pdf/audit/${item.source_type}/${item.source_id}/html`));
    } catch (err) {
      showToast(err.message || 'Failed to generate accessible HTML', 'error');
    } finally {
      setCompanionBusy(false);
    }
  }

  /** Open the saved version when there is one, because that is what gets approved and published. */
  async function openStoredHtml(item) {
    let existing = null;
    try {
      const res = await api(`/api/pdf/companions/${item.source_type}/${item.source_id}`);
      if (res?.html_content) existing = res;
    } catch (err) {
      if (err.status !== 404) {
        showToast(err.message || 'Failed to open the saved accessible HTML', 'error');
        return;
      }
    }
    setPreviewTarget(item);
    setCompanion(existing);
    setSplitView(false);
    setChecklist(EMPTY_CHECKLIST);
    if (existing) setHtmlPreview(savedPreview(existing));
    else await convertStoredPdf(item);
  }

  async function saveCompanionDraft() {
    if (!previewTarget || !htmlPreview?.html) return;
    if (companion?.status === 'approved' && !(await confirmAction({
      title: 'Replace the published version?',
      message: 'Saving this conversion replaces the published accessible version. Residents cannot open it again until the new version is reviewed and approved.',
      confirmLabel: 'Replace with draft',
      danger: true,
    }))) return;
    setCompanionBusy(true);
    try {
      const saved = await api(`/api/pdf/companions/${previewTarget.source_type}/${previewTarget.source_id}`, {
        method: 'PUT',
        body: JSON.stringify({
          title: htmlPreview.title || previewTarget.title || '',
          language: htmlPreview.language || 'en-US',
          html_content: htmlPreview.html,
          source_sha256: htmlPreview.source_sha256 || '',
          source_page_count: htmlPreview.page_count || 0,
          generation_method: 'ocr_deterministic',
          used_ocr: Boolean(htmlPreview.used_ocr),
        }),
      });
      setCompanion(saved);
      setHtmlPreview(savedPreview(saved));
      setChecklist(EMPTY_CHECKLIST);
      showToast('Saved accessible HTML companion as draft', 'ok');
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Failed to save companion draft', 'error');
    } finally {
      setCompanionBusy(false);
    }
  }

  async function approveCompanion() {
    if (!previewTarget || !companion || !htmlPreview?.saved || !checklistReady) return;
    setCompanionBusy(true);
    try {
      const approved = await api(`/api/pdf/companions/${previewTarget.source_type}/${previewTarget.source_id}/approve`, {
        method: 'POST',
        body: JSON.stringify({ ...checklist, expected_updated_at: companion.updated_at || '' }),
      });
      setCompanion(approved);
      showToast('Approved and published accessible HTML companion', 'ok');
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Failed to approve companion', 'error');
      if (err.status === 409) {
        // The source PDF or the saved version changed: show what is stored now, unapproved
        await openStoredHtml(previewTarget);
        await loadAudit();
      }
    } finally {
      setCompanionBusy(false);
    }
  }

  async function handleFileSelected(e) {
    const f = e.target.files?.[0];
    if (uploadBlobUrl) URL.revokeObjectURL(uploadBlobUrl);
    setUploadCheck(null);
    setUploadResult(null);
    if (!f) {
      setUploadBlobUrl('');
      return;
    }
    setUploadBlobUrl(URL.createObjectURL(f));
    setUploadChecking(true);
    try {
      const fd = new FormData();
      fd.append('file', f);
      const check = await api('/api/pdf/check', { method: 'POST', body: fd });
      setUploadCheck(check);
    } catch {
      setUploadCheck(null);
    } finally {
      setUploadChecking(false);
    }
  }

  async function handleUploadRemediate(e) {
    if (e?.preventDefault) e.preventDefault();
    const f = fileRef.current?.files?.[0];
    if (!f) {
      showToast('Select a PDF file first', 'error');
      return;
    }
    setUploadBusy(true);
    setUploadResult(null);
    try {
      const fd = new FormData();
      fd.append('file', f);
      fd.append('title', uploadTitle.trim());
      fd.append('language', uploadLang.trim());
      fd.append('run_ocr', uploadOcr ? 'true' : 'false');
      const res = await api('/api/pdf/remediate', { method: 'POST', body: fd });
      setUploadResult(res);
      const scopeLabel = res.remediation_scope === 'metadata_ocr_only' ? ' — metadata & OCR only (still untagged)' : '';
      showToast(
        `Updated PDF (${res.before?.score ?? 0}% → ${res.after?.score ?? 0}%)${scopeLabel}`,
        res.remediation_scope === 'metadata_ocr_only' ? 'info' : 'ok'
      );
    } catch (err) {
      showToast(err.message || 'PDF remediation failed', 'error');
    } finally {
      setUploadBusy(false);
    }
  }

  async function handleUploadHtml(e) {
    if (e?.preventDefault) e.preventDefault();
    const f = fileRef.current?.files?.[0];
    if (!f) {
      showToast('Select a PDF file first', 'error');
      return;
    }
    setUploadBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', f);
      fd.append('title', uploadTitle.trim());
      const res = await api('/api/pdf/accessible-html', { method: 'POST', body: fd });
      setPreviewTarget(null);
      setCompanion(null);
      setSplitView(Boolean(uploadBlobUrl));
      setHtmlPreview(res);
    } catch (err) {
      showToast(err.message || 'Accessible HTML conversion failed', 'error');
    } finally {
      setUploadBusy(false);
    }
  }

  async function updateRequestStatus(reqItem, nextStatus) {
    try {
      await api(`/api/pdf/remediation-requests/${reqItem.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: nextStatus,
          // Only an edited note is sent, so a status change alone never clears the stored one
          ...(reqItem.id in reqNoteById ? { resolution_note: reqNoteById[reqItem.id] } : {}),
        }),
      });
      setReqNoteById(({ [reqItem.id]: _sent, ...rest }) => rest);
      showToast(`Updated request #${reqItem.id} to ${nextStatus}`, 'ok');
      await loadRequests();
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Failed to update request', 'error');
    }
  }

  async function saveSettings(e) {
    e.preventDefault();
    setSettingsBusy(true);
    try {
      await api('/api/pdf/settings', {
        method: 'PUT',
        body: JSON.stringify({
          publish_policy: policy,
          remediation_sla_days: Number(slaDays || 5),
        }),
      });
      showToast('Saved PDF accessibility policy settings', 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to save settings', 'error');
    } finally {
      setSettingsBusy(false);
    }
  }

  function downloadRemediated() {
    if (!uploadResult?.pdf_base64) return;
    const bin = atob(uploadResult.pdf_base64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
    const blob = new Blob([bytes], { type: 'application/pdf' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = uploadResult.filename || 'remediated.pdf';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  return (
    <section id="section-pdf-accessibility">
      <h1>ADA &amp; PDF Accessibility</h1>
      <p className="muted" style={{ marginTop: '-.25rem', marginBottom: '.9rem' }}>
        Audit stored PDFs for WCAG 2.1 AA / PDF/UA compliance, triage active vs. archived reference documents, review Accessible HTML companions with human QA sign-off, and track remediation requests.
      </p>

      <div className="tabs" role="tablist" aria-label="PDF accessibility sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'audit'} tabIndex={tab === 'audit' ? 0 : -1} type="button" className={`btn sm${tab === 'audit' ? ' active' : ''}`} onClick={() => setTab('audit')}>
          Site-Wide PDF Audit &amp; Remediation
        </button>
        <button role="tab" aria-selected={tab === 'upload'} tabIndex={tab === 'upload' ? 0 : -1} type="button" className={`btn sm${tab === 'upload' ? ' active' : ''}`} onClick={() => setTab('upload')}>
          Check &amp; Remediate Uploaded PDF
        </button>
        <button role="tab" aria-selected={tab === 'requests'} tabIndex={tab === 'requests' ? 0 : -1} type="button" className={`btn sm${tab === 'requests' ? ' active' : ''}`} onClick={() => setTab('requests')}>
          Accessibility Requests{auditSummary?.open_requests ? ` (${auditSummary.open_requests})` : ''}
        </button>
        <button role="tab" aria-selected={tab === 'settings'} tabIndex={tab === 'settings' ? 0 : -1} type="button" className={`btn sm${tab === 'settings' ? ' active' : ''}`} onClick={() => setTab('settings')}>
          Policy &amp; SLA
        </button>
      </div>

      <PdfExportChecklist />

      {tab === 'audit' && (
        <div className="card">
          <div className="between" style={{ gap: '.75rem', flexWrap: 'wrap', marginBottom: '.75rem' }}>
            <div>
              <h2 style={{ margin: 0 }}>Stored PDF Accessibility Audit</h2>
              <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
                Sorted by risk priority (active, resident-facing, missing/stale companion, compliance score).
              </p>
            </div>
            <button type="button" className="btn sm" onClick={() => loadAudit()} disabled={loadingAudit}>
              {loadingAudit ? 'Scanning…' : 'Rescan PDFs'}
            </button>
          </div>

          {auditSummary && (
            <>
              <div
                style={{
                  padding: '.5rem .75rem',
                  marginBottom: '.75rem',
                  borderRadius: '6px',
                  background: '#f8fafc',
                  border: '1px solid var(--border, #e2e8f0)',
                  fontSize: '.85rem',
                }}
              >
                <strong>{auditSummary.active_needing_attention ?? 0}</strong> active PDFs need attention &middot;{' '}
                <strong>{auditSummary.companions_approved ?? 0}</strong> companions approved &middot;{' '}
                <strong>{auditSummary.companions_stale ?? 0}</strong> stale &middot;{' '}
                <strong>{auditSummary.archived_exempt ?? 0}</strong> marked archived reference &middot;{' '}
                <strong>{auditSummary.open_requests ?? 0}</strong> open requests
              </div>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
                  gap: '.65rem',
                  marginBottom: '.85rem',
                }}
              >
                <div style={{ padding: '.6rem .75rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
                  <div className="muted" style={{ fontSize: '.78rem' }}>PDFs Scanned</div>
                  <div style={{ fontWeight: 700, fontSize: '1.1rem' }}>{auditSummary.total}</div>
                </div>
                <div style={{ padding: '.6rem .75rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
                  <div className="muted" style={{ fontSize: '.78rem' }}>Average Score</div>
                  <div style={{ fontWeight: 700, fontSize: '1.1rem' }}>{auditSummary.average_score}%</div>
                </div>
                <div style={{ padding: '.6rem .75rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
                  <div className="muted" style={{ fontSize: '.78rem' }}>Compliant</div>
                  <div style={{ fontWeight: 700, fontSize: '1.1rem', color: '#166534' }}>{auditSummary.compliant}</div>
                </div>
                <div style={{ padding: '.6rem .75rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
                  <div className="muted" style={{ fontSize: '.78rem' }}>Needs Attention</div>
                  <div style={{ fontWeight: 700, fontSize: '1.1rem', color: '#b45309' }}>{auditSummary.needs_attention}</div>
                </div>
                <div style={{ padding: '.6rem .75rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
                  <div className="muted" style={{ fontSize: '.78rem' }}>Non-Compliant</div>
                  <div style={{ fontWeight: 700, fontSize: '1.1rem', color: auditSummary.non_compliant ? '#991b1b' : 'inherit' }}>
                    {auditSummary.non_compliant}
                  </div>
                </div>
              </div>
            </>
          )}

          <div style={{ display: 'flex', gap: '.6rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
            <select value={moduleFilter} onChange={(e) => setModuleFilter(e.target.value)} aria-label="Filter by module" style={{ width: 'auto' }}>
              <option value="all">All modules</option>
              <option value="Agendas">Agendas</option>
              <option value="City Notices">City Notices</option>
              <option value="City Code">City Code</option>
              <option value="Records">Records</option>
            </select>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by compliance status" style={{ width: 'auto' }}>
              <option value="all">All statuses</option>
              <option value="non_compliant">Non-Compliant only</option>
              <option value="needs_attention">Needs Attention only</option>
              <option value="compliant">Compliant only</option>
            </select>
            <select value={triageFilter} onChange={(e) => setTriageFilter(e.target.value)} aria-label="Filter by triage status" style={{ width: 'auto' }}>
              <option value="all">All triage buckets</option>
              <option value="active">Active only</option>
              <option value="archive_candidate">Archive candidates</option>
              <option value="archived_exempt">Archived reference (exempt)</option>
              <option value="companion_approved">Companion approved</option>
              <option value="stale_companion">Stale companions</option>
            </select>
          </div>

          {auditErr && <div role="alert" style={{ color: '#991b1b', marginBottom: '.75rem' }}>{auditErr}</div>}

          {!loadingAudit && auditSummary?.total_available > 0 && (
            <div className="between" role="status" style={{ marginBottom: '.75rem', gap: '.5rem', flexWrap: 'wrap', fontSize: '.86rem' }}>
              <span>
                Checked {auditSummary.scanned} of {auditSummary.total_available} stored PDFs. {auditItems.length} match the filters.
              </span>
              {auditSummary.has_more && (
                <button type="button" className="btn sm" onClick={() => loadAudit(auditSummary.next_offset)}>
                  Check More PDFs
                </button>
              )}
            </div>
          )}

          {auditItems.length === 0 && (loadingAudit || auditErr) ? null : auditItems.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>{auditSummary?.has_more ? 'No match in the PDFs checked so far.' : 'No stored PDFs match the current filter.'}</p>
          ) : (
            <div role="region" aria-label="PDF accessibility audit results" tabIndex={0} style={{ overflowX: 'auto' }}>
              <table aria-label="PDF accessibility audit results" className="table responsive-cards" style={{ width: '100%' }}>
                <thead>
                  <tr>
                    <th scope="col">Document</th>
                    <th scope="col">Module</th>
                    <th scope="col">Triage</th>
                    <th scope="col">Compliance</th>
                    <th scope="col">Findings</th>
                    <th scope="col">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {auditItems.map((it) => {
                    const rowKey = `${it.source_type}:${it.source_id}`;
                    const issues = (it.checks || []).filter((c) => c.status !== 'pass');
                    return (
                      <tr key={rowKey}>
                        <td data-label="Document" style={{ maxWidth: '240px' }}>
                          <div style={{ fontWeight: 600 }}>{it.title}</div>
                          <div className="muted" style={{ fontSize: '.76rem', fontFamily: 'monospace', wordBreak: 'break-all' }}>
                            {it.filename}
                          </div>
                          {it.companion_status && (
                            <div style={{ marginTop: '.2rem' }}>
                              <span className={`badge ${it.companion_status === 'approved' ? 'active' : (it.companion_status === 'stale' ? 'disabled' : 'draft')}`}>
                                Companion: {it.companion_status}
                              </span>
                            </div>
                          )}
                        </td>
                        <td data-label="Module" style={{ whiteSpace: 'nowrap', fontSize: '.85rem' }}>{it.module}</td>
                        <td data-label="Triage" style={{ whiteSpace: 'nowrap', fontSize: '.82rem' }}>
                          <div style={{ display: 'grid', gap: '.25rem' }}>
                            {triageBadge(it.triage_status || 'active')}
                            <select
                              aria-label={`Triage status for ${it.title}`}
                              value={it.triage_status || 'active'}
                              disabled={triageBusyKey === rowKey}
                              onChange={(e) => handleTriageSelect(it, e.target.value)}
                              style={{ fontSize: '.76rem', padding: '.15rem .25rem', width: 'auto' }}
                            >
                              <option value="active">Active</option>
                              <option value="archive_candidate">Archive cand.</option>
                              <option value="archived_exempt">Archived exempt</option>
                            </select>
                            {it.exempt_reason && (
                              <span className="muted" style={{ fontSize: '.72rem', maxWidth: 140, whiteSpace: 'normal' }}>
                                {it.exempt_reason}
                              </span>
                            )}
                          </div>
                        </td>
                        <td data-label="Compliance" style={{ whiteSpace: 'nowrap' }}>{summaryBadge(it.summary, it.score)}</td>
                        <td data-label="Findings" style={{ fontSize: '.8rem', maxWidth: '240px' }}>
                          {issues.length === 0 ? (
                            <span className="muted">All checks passed</span>
                          ) : (
                            issues.map((c) => (
                              <div key={c.id} style={{ color: c.status === 'fail' ? '#991b1b' : '#92400e' }}>
                                • {c.label}
                              </div>
                            ))
                          )}
                        </td>
                        <td data-label="Actions" style={{ whiteSpace: 'nowrap' }}>
                          <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
                            <button
                              type="button"
                              className={`btn sm${it.is_tagged === false || it.is_finalized ? ' primary' : ''}`}
                              aria-label={`View accessible HTML for ${it.title}`}
                              onClick={() => openStoredHtml(it)}
                            >
                              Accessible HTML
                            </button>
                            <button
                              type="button"
                              className="btn sm"
                              aria-label={`Fix metadata and OCR for ${it.title}`}
                              title={it.is_finalized ? 'Finalized agenda PDF is immutable — use Accessible HTML to publish a companion.' : undefined}
                              disabled={remediatingKey === rowKey || Boolean(it.is_finalized)}
                              onClick={() => remediateStored(it)}
                            >
                              {remediatingKey === rowKey ? 'Updating…' : (it.is_finalized ? 'Finalized (Immutable)' : 'Fix Metadata / OCR')}
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'upload' && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Check &amp; Remediate Uploaded PDF</h2>
          <p className="muted" style={{ fontSize: '.88rem' }}>
            Upload any PDF to check it immediately, convert it to Accessible HTML, or update metadata, bookmarks, and optional OCR text layers.
          </p>
          <form onSubmit={handleUploadHtml} style={{ display: 'grid', gap: '.75rem', maxWidth: '620px' }}>
            <div>
              <label htmlFor="pdf-a11y-file" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>PDF File</label>
              <input id="pdf-a11y-file" ref={fileRef} type="file" accept="application/pdf,.pdf" required onChange={handleFileSelected} />
            </div>

            {uploadChecking && <div className="muted" style={{ fontSize: '.84rem' }}>Checking PDF accessibility…</div>}
            {uploadCheck && !uploadCheck.compliant && (
              <div
                role="status"
                style={{
                  padding: '.65rem .8rem',
                  borderRadius: '6px',
                  background: '#fffbeb',
                  borderLeft: '4px solid #d97706',
                  fontSize: '.85rem',
                }}
              >
                <strong>Upload-time check: {uploadCheck.summary} ({uploadCheck.score}%).</strong>{' '}
                {uploadCheck.is_tagged === false && 'This PDF is untagged. '}
                Consider replacing it with a tagged export from the source file, or click <strong>Convert to Accessible HTML</strong> below.
              </div>
            )}
            {uploadCheck && uploadCheck.compliant && (
              <div
                role="status"
                style={{
                  padding: '.55rem .8rem',
                  borderRadius: '6px',
                  background: '#f0fdf4',
                  borderLeft: '4px solid #16a34a',
                  fontSize: '.85rem',
                }}
              >
                <strong>Upload-time check passed ({uploadCheck.score}%).</strong>
              </div>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '.65rem' }}>
              <div>
                <label htmlFor="pdf-a11y-title" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>Document Title (optional)</label>
                <input
                  id="pdf-a11y-title"
                  type="text"
                  value={uploadTitle}
                  onChange={(e) => setUploadTitle(e.target.value)}
                  placeholder="Defaults to filename or existing PDF title"
                />
              </div>
              <div>
                <label htmlFor="pdfaccessibilitypage-language" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>Language (optional)</label>
                <input id="pdfaccessibilitypage-language"
                  type="text"
                  value={uploadLang}
                  onChange={(e) => setUploadLang(e.target.value)}
                  placeholder="Keep the PDF's own"
                />
              </div>
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.45rem', fontSize: '.88rem' }}>
              <input type="checkbox" checked={uploadOcr} onChange={(e) => setUploadOcr(e.target.checked)} />
              Run OCR on scanned pages lacking selectable text
            </label>
            <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
              <button type="submit" className="btn sm primary" disabled={uploadBusy}>
                Convert to Accessible HTML
              </button>
              <button type="button" className="btn sm" disabled={uploadBusy} onClick={handleUploadRemediate}>
                {uploadBusy ? 'Processing…' : 'Fix Metadata / OCR Only'}
              </button>
            </div>
          </form>

          {uploadResult && (
            <div style={{ marginTop: '1.1rem', paddingTop: '1rem', borderTop: '1px solid var(--border, #e2e8f0)' }}>
              <div className="between" style={{ flexWrap: 'wrap', gap: '.6rem', marginBottom: '.75rem' }}>
                <div style={{ display: 'flex', gap: '.6rem', alignItems: 'center', flexWrap: 'wrap' }}>
                  <strong>Before:</strong> {summaryBadge(uploadResult.before?.summary, uploadResult.before?.score)}
                  <span>→</span>
                  <strong>After:</strong> {summaryBadge(uploadResult.after?.summary, uploadResult.after?.score)}
                  {uploadResult.remediation_scope === 'metadata_ocr_only' && (
                    <span className="badge disabled">Metadata/OCR only — Not tagged</span>
                  )}
                </div>
                <button type="button" className="btn sm primary" onClick={downloadRemediated}>
                  Download Updated PDF
                </button>
              </div>
              {uploadResult.remediation_scope === 'metadata_ocr_only' && (
                <div
                  role="status"
                  style={{
                    marginBottom: '.75rem',
                    padding: '.55rem .75rem',
                    borderRadius: '6px',
                    background: '#fffbeb',
                    borderLeft: '4px solid #d97706',
                    fontSize: '.84rem',
                  }}
                >
                  <strong>Document is still untagged.</strong> Metadata and OCR updates alone do not add PDF structure tags (<code>/MarkInfo</code> / <code>/StructTreeRoot</code>). Screen readers will not get headings, lists, or table structure — use <strong>Convert to Accessible HTML</strong> for a WCAG-friendly companion (human review required).
                </div>
              )}
              {uploadResult.actions_taken?.length > 0 && (
                <div style={{ marginBottom: '.75rem', fontSize: '.86rem' }}>
                  <strong>Actions applied:</strong>
                  <ul style={{ margin: '.25rem 0 0 1.2rem' }}>
                    {uploadResult.actions_taken.map((a, i) => <li key={i}>{a}</li>)}
                  </ul>
                </div>
              )}
              <div style={{ display: 'grid', gap: '.4rem' }}>
                {(uploadResult.after?.checks || []).map((c) => (
                  <div
                    key={c.id}
                    style={{
                      padding: '.45rem .65rem',
                      borderRadius: '6px',
                      borderLeft: `4px solid ${c.status === 'fail' ? '#dc2626' : (c.status === 'warn' ? '#d97706' : '#16a34a')}`,
                      background: c.status === 'fail' ? '#fef2f2' : (c.status === 'warn' ? '#fffbeb' : '#f8fafc'),
                      fontSize: '.84rem',
                    }}
                  >
                    <strong>{c.label}:</strong> {c.detail}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'requests' && (
        <div className="card">
          <div className="between" style={{ marginBottom: '.75rem', gap: '.5rem', flexWrap: 'wrap' }}>
            <div>
              <h2 style={{ margin: 0 }}>Accessibility Remediation Requests</h2>
              <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
                Resident requests for accessible versions of PDFs, tracked against your SLA target.
              </p>
            </div>
            <button type="button" className="btn sm" onClick={loadRequests} disabled={loadingReqs}>
              {loadingReqs ? 'Loading…' : 'Refresh'}
            </button>
          </div>
          {requestsErr ? (
            <div className="error-msg" role="alert">
              {requestsErr}{' '}
              <button type="button" className="btn sm" onClick={loadRequests}>Try again</button>
            </div>
          ) : requests.length === 0 && loadingReqs ? null : requests.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>No accessibility remediation requests yet.</p>
          ) : (
            <div style={{ display: 'grid', gap: '.65rem' }}>
              {requests.map((r) => (
                <div key={r.id} style={{ padding: '.7rem .85rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
                  <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap' }}>
                    <strong>{r.document_title}</strong>
                    <span className={`badge ${r.status === 'fulfilled' ? 'active' : (r.status === 'open' ? 'disabled' : 'draft')}`}>
                      {r.status}
                    </span>
                  </div>
                  <div className="muted" style={{ fontSize: '.82rem', margin: '.2rem 0 .45rem' }}>
                    {r.requester_name || 'Anonymous'}{r.requester_email ? ` (${r.requester_email})` : ''} · SLA: {r.sla_target_days}d
                    {r.due_at ? ` · Due ${r.due_at.slice(0, 10)}` : ''}
                  </div>
                  {r.document_url?.startsWith('/') && safeHttpUrl(r.document_url) && (
                    <p style={{ margin: '0 0 .45rem', fontSize: '.86rem' }}>
                      <a href={safeHttpUrl(r.document_url)} target="_blank" rel="noreferrer">
                        Open the document<span className="sr-only"> {r.document_title} (opens in new tab)</span>
                      </a>
                    </p>
                  )}
                  {r.notes && <p style={{ margin: '0 0 .45rem', fontSize: '.86rem' }}>{r.notes}</p>}
                  <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', alignItems: 'center' }}>
                    <input
                      type="text"
                      aria-label={`Resolution note for request ${r.id}`}
                      placeholder="Resolution note (optional)"
                      value={reqNoteById[r.id] ?? r.resolution_note ?? ''}
                      onChange={(e) => { const { value } = e.target; setReqNoteById((prev) => ({ ...prev, [r.id]: value })); }}
                      style={{ flex: '1 1 200px', fontSize: '.82rem' }}
                    />
                    {r.status !== 'in_progress' && r.status !== 'fulfilled' && (
                      <button type="button" className="btn sm" onClick={() => updateRequestStatus(r, 'in_progress')}>
                        Start
                      </button>
                    )}
                    {r.status !== 'fulfilled' && (
                      <button type="button" className="btn sm primary" onClick={() => updateRequestStatus(r, 'fulfilled')}>
                        Mark Fulfilled
                      </button>
                    )}
                    {r.status !== 'declined' && r.status !== 'fulfilled' && (
                      <button type="button" className="btn sm" onClick={() => updateRequestStatus(r, 'declined')}>
                        Decline
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'settings' && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>PDF Accessibility Policy &amp; Turnaround SLA</h2>
          {settingsErr && (
            <div className="error-msg" role="alert">
              {settingsErr}{' '}
              <button type="button" className="btn sm" onClick={loadSettings}>Try again</button>
            </div>
          )}
          {!settingsErr && policy === null && <p className="muted" role="status">Loading policy settings…</p>}
          {policy !== null && <form onSubmit={saveSettings} style={{ display: 'grid', gap: '.85rem', maxWidth: 520 }}>
            <div>
              <label htmlFor="pdf-publish-policy" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>
                Publishing guardrail for untagged PDFs
              </label>
              <select id="pdf-publish-policy" value={policy} onChange={(e) => setPolicy(e.target.value)}>
                <option value="advisory">Advisory mode — warn on untagged PDFs, allow publish</option>
                <option value="strict">Strict mode (default) — require tagged PDF, approved companion, or archived_exempt reason for non-admins</option>
              </select>
            </div>
            <div>
              <label htmlFor="pdf-sla-days" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>
                Remediation request turnaround SLA (business days)
              </label>
              <input
                id="pdf-sla-days"
                type="number"
                min={1}
                max={30}
                value={slaDays}
                onChange={(e) => setSlaDays(Number(e.target.value || 5))}
                style={{ width: 120 }}
              />
            </div>
            <div>
              <button type="submit" className="btn sm primary" disabled={settingsBusy}>
                {settingsBusy ? 'Saving…' : 'Save Policy Settings'}
              </button>
            </div>
          </form>}
        </div>
      )}

      {exemptModal && (
        <ModalDialog
          className="modal-backdrop"
          ariaLabelledBy="pdf-exempt-title"
          onClose={() => setExemptModal(null)}
        >
          <div className="modal-card sm" style={{ maxWidth: 'min(460px, calc(100vw - 1.5rem))' }}>
            <div className="modal-header">
              <h2 id="pdf-exempt-title">Mark as Archived Reference (Exempt)</h2>
              <button type="button" className="btn sm" aria-label="Close dialog" onClick={() => setExemptModal(null)}><span aria-hidden="true">✕</span></button>
            </div>
            <p className="muted" style={{ fontSize: '.86rem' }}>
              ADA Title II’s archived web content exception only applies to historical, unmodified reference documents. If this PDF is later replaced or edited, the exempt flag is automatically revoked.
            </p>
            <label htmlFor="pdf-exempt-reason" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>
              Justification / attorney note (required, min 8 chars)
            </label>
            <textarea
              id="pdf-exempt-reason"
              rows={3}
              value={exemptReason}
              onChange={(e) => setExemptReason(e.target.value)}
              placeholder="e.g., Pre-compliance historical report kept unmodified for archival reference."
              style={{ width: '100%' }}
            />
            <div className="modal-footer">
              <button type="button" className="btn" onClick={() => setExemptModal(null)}>Cancel</button>
              <button
                type="button"
                className="btn primary"
                disabled={exemptReason.trim().length < 8}
                onClick={() => updateTriage(exemptModal, 'archived_exempt', exemptReason.trim())}
              >
                Save Exempt Status
              </button>
            </div>
          </div>
        </ModalDialog>
      )}

      {htmlPreview && (
        <ModalDialog
          className="modal-backdrop"
          ariaLabelledBy="pdf-html-preview-title"
          onClose={() => setHtmlPreview(null)}
        >
          <div className="modal-card lg" style={{ maxWidth: splitView ? 'min(1120px, calc(100vw - 1.5rem))' : 'min(780px, calc(100vw - 1.5rem))' }}>
            <div className="between" style={{ marginBottom: '.65rem', gap: '.5rem', flexWrap: 'wrap' }}>
              <div>
                <h2 id="pdf-html-preview-title" style={{ margin: 0 }}>{htmlPreview.title}</h2>
                <div className="muted" style={{ fontSize: '.8rem', display: 'flex', gap: '.45rem', alignItems: 'center', flexWrap: 'wrap' }}>
                  <span>{htmlPreview.page_count} page(s){htmlPreview.used_ocr ? ' · OCR text extracted' : ''}</span>
                  {companion && (
                    <span className={`badge ${companion.status === 'approved' ? 'active' : (companion.status === 'stale' ? 'disabled' : 'draft')}`}>
                      Companion: {companion.status}
                    </span>
                  )}
                  {previewTarget && companion?.status === 'approved' && (
                    <a
                      href={`/api/pdf/public/companions/${previewTarget.source_type}/${previewTarget.source_id}`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Public link (opens in new tab)
                    </a>
                  )}
                </div>
              </div>
              <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
                {uploadBlobUrl && !previewTarget && (
                  <button type="button" className="btn sm" onClick={() => setSplitView((v) => !v)}>
                    {splitView ? 'Single View' : 'Side-by-Side PDF'}
                  </button>
                )}
                {previewTarget && htmlPreview.saved && (
                  <button type="button" className="btn sm" disabled={companionBusy} onClick={() => convertStoredPdf(previewTarget)}>
                    {companionBusy ? 'Working…' : 'Convert the PDF Again'}
                  </button>
                )}
                {previewTarget && !htmlPreview.saved && (
                  <>
                    {companion && (
                      <button type="button" className="btn sm" disabled={companionBusy} onClick={() => setHtmlPreview(savedPreview(companion))}>
                        Back to Saved Version
                      </button>
                    )}
                    <button type="button" className="btn sm primary" disabled={companionBusy} onClick={saveCompanionDraft}>
                      {companion ? 'Replace Saved Version' : 'Save Companion Draft'}
                    </button>
                  </>
                )}
                <button type="button" className="btn sm" onClick={() => setHtmlPreview(null)}>Close</button>
              </div>
            </div>

            {previewTarget && (
              <p style={{ margin: '0 0 .65rem', fontSize: '.84rem' }}>
                {htmlPreview.saved
                  ? 'This is the saved version. It is what residents see once approved.'
                  : `This is a new conversion and is not saved.${companion ? ' The saved version has not changed.' : ''}`}
              </p>
            )}
            {htmlPreview.saved && companion?.status === 'stale' && (
              <div className="error-msg" role="alert" style={{ marginBottom: '.65rem' }}>
                The PDF changed after this version was saved, so it cannot be approved. Convert the PDF again and review the result.
              </div>
            )}
            {htmlPreview.warnings?.length > 0 && (
              <div className="error-msg" role="alert" style={{ marginBottom: '.65rem' }}>
                {htmlPreview.warnings.map((w, i) => <div key={i}>{w}</div>)}
              </div>
            )}

            <div
              role="note"
              style={{
                marginBottom: '.65rem',
                padding: '.45rem .65rem',
                borderRadius: '6px',
                background: '#f8fafc',
                border: '1px solid var(--border, #e2e8f0)',
                fontSize: '.8rem',
                color: '#334155',
              }}
            >
              <strong>Automated extraction note:</strong> This converter outputs plain page-by-page paragraphs (<code>&lt;h2&gt;Page N&lt;/h2&gt;</code> and <code>&lt;p&gt;</code>) and does not infer headings, lists, or table headers. Verify reading order and add or correct semantic structure for complex documents before publishing.
            </div>

            {riskTokens.length > 0 && (
              <div style={{ marginBottom: '.65rem', padding: '.45rem .65rem', borderRadius: '6px', background: '#fffbeb', border: '1px solid #fde68a', fontSize: '.8rem' }}>
                <strong>Verify risky values (amounts/dates):</strong>{' '}
                {riskTokens.map((tok, i) => (
                  <code key={i} style={{ marginRight: '.35rem', background: '#fef3c7', padding: '.05rem .25rem', borderRadius: '4px' }}>{tok}</code>
                ))}
              </div>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: splitView && uploadBlobUrl ? '1fr 1fr' : '1fr', gap: '.75rem' }}>
              {splitView && uploadBlobUrl && (
                <iframe
                  title="Original source PDF"
                  src={uploadBlobUrl}
                  style={{ width: '100%', height: '55vh', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}
                />
              )}
              {htmlPreview.saved ? (
                <iframe
                  title="Saved accessible version"
                  sandbox=""
                  srcDoc={htmlPreview.html}
                  style={{ width: '100%', height: '55vh', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px', background: '#fff' }}
                />
              ) : <div
                role="region"
                aria-label="Converted text"
                tabIndex={0}
                style={{
                  maxHeight: '55vh',
                  overflowY: 'auto',
                  padding: '.85rem',
                  border: '1px solid var(--border, #e2e8f0)',
                  borderRadius: '8px',
                  background: '#fff',
                  lineHeight: 1.55,
                }}
              >
                <article className="accessible-pdf-doc">
                  {(htmlPreview.pages || []).map((pg) => (
                    <section key={pg.page} aria-label={`Page ${pg.page}`}>
                      <h3>Page {pg.page}</h3>
                      {pg.paragraphs && pg.paragraphs.length > 0 ? (
                        pg.paragraphs.map((para, idx) => (
                          <p key={idx} style={{ whiteSpace: 'pre-line' }}>{para}</p>
                        ))
                      ) : (
                        <p><em>No extractable text on this page.</em></p>
                      )}
                    </section>
                  ))}
                </article>
              </div>}
            </div>

            {previewTarget && htmlPreview.saved && companion && !['approved', 'stale'].includes(companion.status) && (
              <div style={{ marginTop: '.75rem', padding: '.7rem .85rem', borderRadius: '8px', border: '1px solid var(--border, #e2e8f0)', background: '#f8fafc' }}>
                <strong style={{ display: 'block', fontSize: '.88rem', marginBottom: '.4rem' }}>
                  Human QA Sign-Off Checklist (required before publishing)
                </strong>
                <div style={{ display: 'grid', gap: '.3rem', fontSize: '.84rem', marginBottom: '.55rem' }}>
                  <label style={{ display: 'flex', gap: '.45rem', alignItems: 'center' }}>
                    <input type="checkbox" checked={checklist.numbers_dates_checked} onChange={(e) => { const { checked } = e.target; setChecklist((c) => ({ ...c, numbers_dates_checked: checked })); }} />
                    Numbers, dates, and dollar amounts verified against the source PDF
                  </label>
                  <label style={{ display: 'flex', gap: '.45rem', alignItems: 'center' }}>
                    <input type="checkbox" checked={checklist.headings_tables_order_checked} onChange={(e) => { const { checked } = e.target; setChecklist((c) => ({ ...c, headings_tables_order_checked: checked })); }} />
                    Headings, lists, and table headers read in the right order
                  </label>
                  <label style={{ display: 'flex', gap: '.45rem', alignItems: 'center' }}>
                    <input type="checkbox" checked={checklist.alt_text_checked} onChange={(e) => { const { checked } = e.target; setChecklist((c) => ({ ...c, alt_text_checked: checked })); }} />
                    Meaningful images/charts have alt text (or are marked decorative)
                  </label>
                  <label style={{ display: 'flex', gap: '.45rem', alignItems: 'center' }}>
                    <input type="checkbox" checked={checklist.visual_keyboard_checked} onChange={(e) => { const { checked } = e.target; setChecklist((c) => ({ ...c, visual_keyboard_checked: checked })); }} />
                    Spot-checked visually / with keyboard (optional screen-reader check)
                  </label>
                </div>
                <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
                  <input
                    type="text"
                    aria-label="Optional reviewer note"
                    placeholder="Optional reviewer note"
                    value={checklist.review_note}
                    onChange={(e) => { const { value } = e.target; setChecklist((c) => ({ ...c, review_note: value })); }}
                    style={{ flex: '1 1 220px', fontSize: '.84rem' }}
                  />
                  <button type="button" className="btn sm primary" disabled={companionBusy || !checklistReady} onClick={approveCompanion}>
                    Approve &amp; Publish
                  </button>
                </div>
              </div>
            )}
          </div>
        </ModalDialog>
      )}
    </section>
  );
}
