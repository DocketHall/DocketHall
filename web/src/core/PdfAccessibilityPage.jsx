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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { handleTabListKeyDown } from './a11y.js';
import { api } from './api.js';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';

const TABS = ['audit', 'upload'];

function summaryBadge(summary, score) {
  const cls = summary === 'Compliant' ? 'active' : (summary === 'Needs Attention' ? 'draft' : 'disabled');
  return <span className={`badge ${cls}`}>{summary} ({score}%)</span>;
}

export default function PdfAccessibilityPage() {
  const showToast = useToast();
  const [tab, setTab] = useUrlTab('pdf-accessibility', TABS, 'audit');

  // Site-wide audit state
  const [moduleFilter, setModuleFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [loadingAudit, setLoadingAudit] = useState(true);
  const [auditErr, setAuditErr] = useState('');
  const [auditSummary, setAuditSummary] = useState(null);
  const [auditItems, setAuditItems] = useState([]);
  const [remediatingKey, setRemediatingKey] = useState('');

  // Accessible HTML preview modal
  const [htmlPreview, setHtmlPreview] = useState(null);
  const [previewTarget, setPreviewTarget] = useState(null);
  const [companion, setCompanion] = useState(null);
  const [companionBusy, setCompanionBusy] = useState(false);
  const htmlDlgRef = useRef(null);

  // Ad-hoc upload remediation state
  const fileRef = useRef(null);
  const [uploadTitle, setUploadTitle] = useState('');
  const [uploadLang, setUploadLang] = useState('en-US');
  const [uploadOcr, setUploadOcr] = useState(true);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);

  useEffect(() => {
    const dlg = htmlDlgRef.current;
    if (!dlg) return;
    if (htmlPreview && !dlg.open) dlg.showModal();
    if (!htmlPreview && dlg.open) dlg.close();
  }, [htmlPreview]);

  const loadAudit = useCallback(async () => {
    setLoadingAudit(true);
    setAuditErr('');
    try {
      const qs = new URLSearchParams({ module: moduleFilter, status: statusFilter });
      const res = await api(`/api/pdf/audit?${qs.toString()}`);
      setAuditSummary(res.summary || null);
      setAuditItems(res.items || []);
    } catch (err) {
      setAuditErr(err.message || 'Failed to run PDF accessibility audit');
    } finally {
      setLoadingAudit(false);
    }
  }, [moduleFilter, statusFilter]);

  useEffect(() => {
    loadAudit();
  }, [loadAudit]);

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
          language: 'en-US',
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

  async function openStoredHtml(item) {
    try {
      const res = await api(`/api/pdf/audit/${item.source_type}/${item.source_id}/html`);
      setPreviewTarget(item);
      setCompanion(null);
      setHtmlPreview(res);
      try {
        const existing = await api(`/api/pdf/companions/${item.source_type}/${item.source_id}`);
        setCompanion(existing);
      } catch {
        setCompanion(null);
      }
    } catch (err) {
      showToast(err.message || 'Failed to generate accessible HTML', 'error');
    }
  }

  async function saveCompanionDraft() {
    if (!previewTarget || !htmlPreview?.html) return;
    setCompanionBusy(true);
    try {
      const saved = await api(`/api/pdf/companions/${previewTarget.source_type}/${previewTarget.source_id}`, {
        method: 'PUT',
        body: JSON.stringify({
          title: htmlPreview.title || previewTarget.title || '',
          language: 'en-US',
          html_content: htmlPreview.html,
          source_object_key: previewTarget.object_key || '',
          source_page_count: htmlPreview.page_count || 0,
          generation_method: 'ocr_deterministic',
          used_ocr: Boolean(htmlPreview.used_ocr),
        }),
      });
      setCompanion(saved);
      showToast('Saved accessible HTML companion as draft', 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to save companion draft', 'error');
    } finally {
      setCompanionBusy(false);
    }
  }

  async function approveCompanion() {
    if (!previewTarget || !companion) return;
    setCompanionBusy(true);
    try {
      const approved = await api(`/api/pdf/companions/${previewTarget.source_type}/${previewTarget.source_id}/approve`, {
        method: 'POST',
      });
      setCompanion(approved);
      showToast('Approved and published accessible HTML companion', 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to approve companion', 'error');
    } finally {
      setCompanionBusy(false);
    }
  }

  async function handleUploadRemediate(e) {
    e.preventDefault();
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
      fd.append('language', uploadLang.trim() || 'en-US');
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

  async function handleUploadHtml() {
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
      setHtmlPreview(res);
    } catch (err) {
      showToast(err.message || 'Accessible HTML conversion failed', 'error');
    } finally {
      setUploadBusy(false);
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
        Audit stored PDFs for WCAG 2.1 AA / PDF/UA compliance, remediate metadata, bookmarks, and scanned OCR text layers, or generate accessible HTML companions.
      </p>

      <div className="tabs" role="tablist" aria-label="PDF accessibility sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'audit'} tabIndex={tab === 'audit' ? 0 : -1} type="button" className={`btn sm${tab === 'audit' ? ' active' : ''}`} onClick={() => setTab('audit')}>
          Site-Wide PDF Audit &amp; Remediation
        </button>
        <button role="tab" aria-selected={tab === 'upload'} tabIndex={tab === 'upload' ? 0 : -1} type="button" className={`btn sm${tab === 'upload' ? ' active' : ''}`} onClick={() => setTab('upload')}>
          Check &amp; Remediate Uploaded PDF
        </button>
      </div>

      <details className="card" style={{ marginBottom: '.85rem', padding: '.6rem .85rem' }}>
        <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: '.9rem' }}>
          Upstream Clerk Export Checklist (Creating Accessible PDFs at the Source)
        </summary>
        <ul style={{ margin: '.45rem 0 0 1.25rem', fontSize: '.84rem', lineHeight: 1.55 }}>
          <li>Use built-in Heading styles (Heading 1 → Heading 2 → Heading 3) in Word, Google Docs, or InDesign.</li>
          <li>Add descriptive alt text to logos, seals, maps, charts, and photos.</li>
          <li>Use real tables with header rows (never layout tables or screenshots of tables).</li>
          <li>Set Document Title and Language (e.g., <code>en-US</code>) before exporting.</li>
          <li>Enable <strong>“Tagged PDF” / “Document structure tags for accessibility”</strong> on export — retrofitting untagged PDFs later is unreliable and requires human review.</li>
          <li>For third-party PDFs you cannot re-export, publish a reviewed <strong>Accessible HTML</strong> companion alongside the original PDF.</li>
        </ul>
      </details>

      {tab === 'audit' && (
        <div className="card">
          <div className="between" style={{ gap: '.75rem', flexWrap: 'wrap', marginBottom: '.75rem' }}>
            <div>
              <h2 style={{ margin: 0 }}>Stored PDF Accessibility Audit</h2>
              <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
                Scans uploaded PDFs across Agendas, City Notices, City Code, and Records Repository.
              </p>
            </div>
            <button type="button" className="btn sm" onClick={loadAudit} disabled={loadingAudit}>
              {loadingAudit ? 'Scanning…' : 'Rescan PDFs'}
            </button>
          </div>

          {auditSummary && (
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
          </div>

          {auditErr && <div role="alert" style={{ color: '#991b1b', marginBottom: '.75rem' }}>{auditErr}</div>}

          {!loadingAudit && auditItems.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>No stored PDFs match the current filter.</p>
          ) : (
            <div role="region" aria-label="PDF accessibility audit results" tabIndex={0} style={{ overflowX: 'auto' }}>
              <table aria-label="PDF accessibility audit results" className="table responsive-cards" style={{ width: '100%' }}>
                <thead>
                  <tr>
                    <th scope="col">Document</th>
                    <th scope="col">Module</th>
                    <th scope="col">Pages</th>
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
                        </td>
                        <td data-label="Module" style={{ whiteSpace: 'nowrap', fontSize: '.85rem' }}>{it.module}</td>
                        <td data-label="Pages" style={{ whiteSpace: 'nowrap', fontSize: '.85rem' }}>{it.page_count}</td>
                        <td data-label="Compliance" style={{ whiteSpace: 'nowrap' }}>{summaryBadge(it.summary, it.score)}</td>
                        <td data-label="Findings" style={{ fontSize: '.8rem', maxWidth: '260px' }}>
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
                              className={`btn sm${it.is_tagged === false ? ' primary' : ''}`}
                              aria-label={`View accessible HTML for ${it.title}`}
                              onClick={() => openStoredHtml(it)}
                            >
                              Accessible HTML
                            </button>
                            <button
                              type="button"
                              className="btn sm"
                              aria-label={`Fix metadata and OCR for ${it.title}`}
                              disabled={remediatingKey === rowKey}
                              onClick={() => remediateStored(it)}
                            >
                              {remediatingKey === rowKey ? 'Updating…' : 'Fix Metadata / OCR'}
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
            Upload any PDF to set its document title, primary language, DisplayDocTitle preference, page bookmarks, and optional OCR text layer for scanned pages.
          </p>
          <form onSubmit={handleUploadRemediate} style={{ display: 'grid', gap: '.75rem', maxWidth: '580px' }}>
            <div>
              <label htmlFor="pdf-a11y-file" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>PDF File</label>
              <input id="pdf-a11y-file" ref={fileRef} type="file" accept="application/pdf,.pdf" required />
            </div>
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
                <label htmlFor="pdfaccessibilitypage-language" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>Language</label>
                <input id="pdfaccessibilitypage-language"
                  type="text"
                  value={uploadLang}
                  onChange={(e) => setUploadLang(e.target.value)}
                  placeholder="en-US"
                />
              </div>
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.45rem', fontSize: '.88rem' }}>
              <input type="checkbox" checked={uploadOcr} onChange={(e) => setUploadOcr(e.target.checked)} />
              Run OCR on scanned pages lacking selectable text
            </label>
            <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
              <button type="button" className="btn sm primary" disabled={uploadBusy} onClick={handleUploadHtml}>
                Convert to Accessible HTML
              </button>
              <button type="submit" className="btn sm" disabled={uploadBusy}>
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

      <dialog
        ref={htmlDlgRef}
        aria-labelledby="pdf-html-preview-title"
        onCancel={(e) => { e.preventDefault(); setHtmlPreview(null); }}
        style={{ maxWidth: 760, width: '92vw' }}
      >
        {htmlPreview && (
          <div>
            <div className="between" style={{ marginBottom: '.65rem', gap: '.5rem', flexWrap: 'wrap' }}>
              <div>
                <h2 id="pdf-html-preview-title" style={{ margin: 0 }}>{htmlPreview.title}</h2>
                <div className="muted" style={{ fontSize: '.8rem', display: 'flex', gap: '.45rem', alignItems: 'center', flexWrap: 'wrap' }}>
                  <span>{htmlPreview.page_count} page(s){htmlPreview.used_ocr ? ' · OCR text extracted' : ''}</span>
                  {companion && (
                    <span className={`badge ${companion.status === 'approved' ? 'active' : 'draft'}`}>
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
                {previewTarget && (
                  <>
                    <button type="button" className="btn sm" disabled={companionBusy} onClick={saveCompanionDraft}>
                      {companion ? 'Update Draft' : 'Save Companion Draft'}
                    </button>
                    {companion && companion.status !== 'approved' && (
                      <button type="button" className="btn sm primary" disabled={companionBusy} onClick={approveCompanion}>
                        Approve &amp; Publish
                      </button>
                    )}
                  </>
                )}
                <button type="button" className="btn sm" onClick={() => setHtmlPreview(null)}>Close</button>
              </div>
            </div>
            <div
              style={{
                maxHeight: '65vh',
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
            </div>
          </div>
        )}
      </dialog>
    </section>
  );
}
