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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import { api, formatDate, formatDateOnly } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { warnPdf } from '../../core/warnPdf.js';
import { usePdfUpload } from '../records/shared/usePdfUpload.js';
import { StructuredCodeBody } from './codeHelpers.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';

function savedFields(section) {
  return {
    section_number: section.section_number || '',
    article: section.article || '',
    title: section.title || '',
    ordinance_ref: section.ordinance_ref || '',
    effective_date: section.effective_date || '',
    summary: section.summary || '',
    body: section.body || '',
    source_pdf_url: section.source_pdf_url || '',
    is_published: !!section.is_published,
  };
}

/** Edits one section. To load another section, or a newer copy of this one, remount it with a new `key`. */
export function SectionEditor({ section, me, allSectionsMap, onBack, onSaved, onReload }) {
  // The copy on the server as this editor last saw it: saves send only what differs from it
  const [saved, setSaved] = useState(() => ({ fields: savedFields(section), updatedAt: section.updated_at || '' }));
  const [secNum, setSecNum] = useState(section.section_number);
  const [article, setArticle] = useState(section.article || '');
  const [title, setTitle] = useState(section.title);
  const [ordinance, setOrdinance] = useState(section.ordinance_ref || '');
  const [effDate, setEffDate] = useState(section.effective_date || '');
  const [summary, setSummary] = useState(section.summary || '');
  const [body, setBody] = useState(section.body || '');
  const [sourceUrl, setSourceUrl] = useState(section.source_pdf_url || '');
  const [published, setPublished] = useState(!!section.is_published);
  const [changeSummary, setChangeSummary] = useState('');
  const [revisions, setRevisions] = useState([]);
  const [revisionsErr, setRevisionsErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [saveErr, setSaveErr] = useState(null); // { message, stale }
  const [fieldError, setFieldError] = useState(null);
  const [notices, setNotices] = useState([]);
  const [saveWarnings, setSaveWarnings] = useState([]);
  const [previewMode, setPreviewMode] = useState(false);
  const [imgModalOpen, setImgModalOpen] = useState(false);
  const [imgFile, setImgFile] = useState(null);
  const [imgUrlInput, setImgUrlInput] = useState('');
  const [imgAlt, setImgAlt] = useState('');
  const [imgCaption, setImgCaption] = useState('');
  const [imgBusy, setImgBusy] = useState(false);
  const [imgErr, setImgErr] = useState('');
  const taRef = useRef(null);
  const headingRef = useRef(null);
  const showToast = useToast();
  const { uploadFile, overrideDialog } = usePdfUpload(me);

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const showFailure = (err) => {
    if (err?.status === 409) {
      setSaveErr({ message: err.message, stale: /after you opened it/i.test(err.message) });
    } else {
      setFieldError(err);
    }
  };

  /** Record what the server now holds, so later saves compare against it. */
  const noteSaved = (fields, updatedAt) => {
    setSaved((prev) => ({ fields: { ...prev.fields, ...fields }, updatedAt: updatedAt || prev.updatedAt }));
  };

  const fillBlankMetadata = (res) => {
    if (!ordinance.trim() && res.ordinance_ref) setOrdinance(res.ordinance_ref);
    if (!effDate.trim() && res.effective_date) setEffDate(res.effective_date);
  };

  const insertImageMarkdown = (url, alt, caption = '') => {
    // No filler: an empty description is reported to staff by the accessibility check.
    const cleanAlt = (alt || '').replace(/[[\]]/g, '').trim();
    const capLine = caption && caption.trim() ? `\n*${caption.trim()}*` : '';
    const el = taRef.current;
    const src = String(body || '');
    const start = el ? el.selectionStart : src.length;
    const end = el ? el.selectionEnd : src.length;
    const needBefore = start > 0 && src[start - 1] !== '\n' ? '\n\n' : (start > 1 && src[start - 2] !== '\n' ? '\n' : '');
    const snippet = `${needBefore}![${cleanAlt}](${url})${capLine}\n\n`;
    const next = `${src.slice(0, start)}${snippet}${src.slice(end)}`;
    setBody(next);
    setImgModalOpen(false);
    setImgFile(null);
    setImgUrlInput('');
    setImgAlt('');
    setImgCaption('');
    setImgErr('');
    requestAnimationFrame(() => {
      if (!taRef.current) return;
      taRef.current.focus();
      const pos = start + snippet.length;
      taRef.current.setSelectionRange(pos, pos);
    });
  };

  const handleUploadImage = async () => {
    if (!imgFile) {
      setImgErr('Select an image file (PNG, JPEG, GIF, or WEBP).');
      return;
    }
    if (!imgAlt.trim()) {
      setImgErr('Alternative (Alt) Text is required for accessibility.');
      return;
    }
    setImgBusy(true);
    setImgErr('');
    try {
      const fd = new FormData();
      fd.append('file', imgFile);
      const res = await api(`/api/codification/sections/${section.id}/images`, {
        method: 'POST',
        body: fd,
      });
      if (res?.url) {
        insertImageMarkdown(res.url, imgAlt, imgCaption);
        showToast('Image uploaded and inserted into section text', 'ok');
      }
    } catch (err) {
      setImgErr(err.message || 'Image upload failed');
    } finally {
      setImgBusy(false);
    }
  };

  const loadRevisions = useCallback(async () => {
    try {
      const list = await api(`/api/codification/sections/${section.id}/revisions`);
      setRevisions(Array.isArray(list) ? list : []);
      setRevisionsErr('');
    } catch (err) {
      setRevisionsErr(err.message || 'The revision history could not be loaded.');
    }
  }, [section.id]);

  useEffect(() => {
    loadRevisions();
  }, [loadRevisions]);

  const refreshAfterSave = async () => {
    await loadRevisions();
    await onSaved();
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaveErr(null);
    setFieldError(null);
    const current = {
      section_number: secNum.trim(),
      article: article.trim(),
      title: title.trim(),
      ordinance_ref: ordinance.trim(),
      effective_date: effDate.trim(),
      summary: summary.trim(),
      body,
      source_pdf_url: sourceUrl.trim(),
      is_published: published,
    };
    const changes = Object.fromEntries(Object.entries(current).filter(([k, v]) => v !== saved.fields[k]));
    if (changeSummary.trim()) changes.change_summary = changeSummary.trim();
    if (!Object.keys(changes).length) {
      showToast('No changes to save', 'ok');
      return;
    }
    setBusy(true);
    try {
      const res = await api(`/api/codification/sections/${section.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ ...changes, expected_updated_at: saved.updatedAt || undefined }),
      });
      noteSaved(current, res?.updated_at);
      setChangeSummary('');
      setNotices([]);
      setSaveWarnings(res?.warnings || []);
      showToast(`Saved Section ${current.section_number}`, 'ok');
      await refreshAfterSave();
    } catch (err) {
      showFailure(err);
    } finally {
      setBusy(false);
    }
  };

  const reloadSection = async () => {
    if (!(await confirmAction({
      title: 'Reload this section?',
      message: 'This loads the version that is saved now. Anything you typed here since your last save will be lost, so copy it first if you need it.',
      confirmLabel: 'Reload section',
      danger: true,
    }))) return;
    await onReload?.();
  };

  const handleSplit = async () => {
    setBusy(true);
    setSaveErr(null);
    try {
      const res = await api(`/api/codification/sections/${section.id}/split?apply=true`, {
        method: 'POST',
        body: JSON.stringify({ body, expected_updated_at: saved.updatedAt || undefined }),
      });
      if (res.applied) {
        const text = res.preamble || '';
        setBody(text);
        fillBlankMetadata(res);
        noteSaved({ body: text, ordinance_ref: res.ordinance_ref || '', effective_date: res.effective_date || '' }, res.updated_at);
        showToast(`Split into ${res.children_count} child section(s) (${res.scheme})`, 'ok');
        await refreshAfterSave();
      } else {
        showToast('No sub-sections (e.g. 1., 2. or (a), (b)) detected to split', 'ok');
      }
    } catch (err) {
      showFailure(err);
    } finally {
      setBusy(false);
    }
  };

  const handleExtract = async () => {
    if (body.trim() && !(await confirmAction({
      title: 'Replace the text in the editor?',
      message: 'The text read from the PDF will replace the text in the editor. Nothing is saved until you choose Save Section.',
      confirmLabel: 'Replace text',
      danger: true,
    }))) return;
    setBusy(true);
    setNotices([]);
    try {
      const res = await api(`/api/codification/sections/${section.id}/extract-pdf`, { method: 'POST' });
      setNotices(res.warnings || []);
      if (res.text) {
        setBody(res.text);
        fillBlankMetadata(res);
        if (!changeSummary.trim()) setChangeSummary(`Imported formatted text from PDF (${res.pages} page(s)${res.used_ocr ? ', OCR' : ''})`);
        showToast(`Extracted ${res.pages} page(s)${res.used_ocr ? ' via OCR' : ''} — review and click Save Section`, 'ok');
      } else {
        showToast('No extractable text found in PDF', 'error');
      }
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handlePdfUpload = async (file) => {
    const hasText = Boolean(body.trim());
    const replaceText = hasText && await confirmAction({
      title: 'Replace the section text?',
      message: `Attach "${file.name}" and replace this section's text with the text in the PDF? Choose "Keep my text" to attach the PDF without changing the text.`,
      confirmLabel: 'Replace text',
      cancelLabel: 'Keep my text',
      danger: true,
    });
    setBusy(true);
    setSaveErr(null);
    setNotices([]);
    try {
      await warnPdf(file, showToast);
      const res = await uploadFile(`/api/codification/sections/${section.id}/pdf`, file, {
        auto_extract: String(!hasText || replaceText),
        replace_text: String(replaceText),
        split_children: 'true',
        enable_ocr: 'true',
        expected_updated_at: saved.updatedAt,
      });
      setNotices(res.warnings || []);
      if (res.extracted) {
        setBody(res.body || '');
        fillBlankMetadata(res);
        noteSaved({ body: res.body || '', ordinance_ref: res.ordinance_ref || '', effective_date: res.effective_date || '' }, res.updated_at);
        showToast(
          `PDF uploaded (${res.pages}p${res.used_ocr ? ', OCR' : ''}${res.children_created ? `, ${res.children_created} child sections created` : ''})`,
          'ok',
        );
      } else {
        noteSaved({}, res.updated_at);
        showToast(res.text_kept || hasText ? 'Official PDF uploaded. The section text was not changed.' : 'Official PDF uploaded', 'ok');
      }
      await refreshAfterSave();
    } catch (err) {
      showFailure(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section id="section-codification-admin">
      <div className="between" style={{ marginBottom: '.85rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem', flexWrap: 'wrap' }}>
          <button type="button" className="btn sm" onClick={onBack}><span aria-hidden="true">←</span> Back to Code Chapters</button>
          <h1 ref={headingRef} tabIndex={-1} style={{ margin: 0 }}>Section {saved.fields.section_number} — {saved.fields.title}</h1>
        </div>
        <div className="actions">
          <a className="btn sm" href={`/api/codification/sections/${section.id}/pdf`} target="_blank" rel="noreferrer">View Section PDF<span className="sr-only"> (opens in new tab)</span></a>
          <a className="btn sm" href={`/code?sec=${encodeURIComponent(saved.fields.section_number)}`} target="_blank" rel="noreferrer">Public Reader<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      <div className="card">
        <form onSubmit={handleSave}>
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ minWidth: '110px' }}>
              <label htmlFor="sectioneditor-section">Section # (required)</label>
              <input id="sectioneditor-section" required name="section_number" value={secNum} onChange={(e) => setSecNum(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 2, minWidth: '210px' }}>
              <label htmlFor="sectioneditor-section-title">Section Title (required)</label>
              <input id="sectioneditor-section-title" required name="title" value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '210px' }}>
              <label htmlFor="sectioneditor-article-division-optional">Article / Division (optional)</label>
              <input id="sectioneditor-article-division-optional" placeholder="e.g. Article I — In General" name="article" value={article} onChange={(e) => setArticle(e.target.value)} />
            </div>
            <div className="field" style={{ minWidth: '130px' }}>
              <label htmlFor="sectioneditor-ordinance-ref">Ordinance Ref</label>
              <input id="sectioneditor-ordinance-ref" placeholder="e.g. Ord. 2024-03" name="ordinance_ref" value={ordinance} onChange={(e) => setOrdinance(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="sectioneditor-effective-date">Effective Date</label>
              <input id="sectioneditor-effective-date" type="date" name="effective_date" value={effDate} onChange={(e) => setEffDate(e.target.value)} />
            </div>
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="sectioneditor-official-pdf-url-external-or">Official PDF URL (external or fallback)</label>
            <input id="sectioneditor-official-pdf-url-external-or" placeholder="https://..." name="source_pdf_url" value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} />
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="sectioneditor-in-plain-english-optional-re">In Plain English (optional resident summary)</label>
            <input id="sectioneditor-in-plain-english-optional-re" placeholder="e.g., Sheds under 144 sq ft need a Zoning Permit and must sit back from lot lines." name="summary" value={summary} onChange={(e) => setSummary(e.target.value)} />
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <div className="between" style={{ marginBottom: '.3rem' }}>
              <label htmlFor="sectioneditor-codified-text" style={{ margin: 0 }}>Codified Text</label>
              <div className="actions">
                <button
                  type="button"
                  aria-pressed={!previewMode}
                  className={`btn sm${!previewMode ? ' primary' : ''}`}
                  onClick={() => setPreviewMode(false)}
                >
                  Edit Text
                </button>
                <button
                  type="button"
                  aria-pressed={previewMode}
                  className={`btn sm${previewMode ? ' primary' : ''}`}
                  onClick={() => setPreviewMode(true)}
                >
                  Formatted Preview
                </button>
                <BusyButton
                  type="button"
                  className="btn sm"
                  busy={busy}
                  onClick={() => {
                    setImgErr('');
                    setPreviewMode(false);
                    setImgModalOpen(true);
                  }}
                >
                  Insert Image
                </BusyButton>
                <BusyButton
                  type="button"
                  className="btn sm"
                  busy={busy || !body.trim()}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      const res = await api(`/api/codification/sections/${section.id}/reformat`, {
                        method: 'POST',
                        body: JSON.stringify({ body }),
                      });
                      if (res.body) {
                        setBody(res.body);
                        fillBlankMetadata(res);
                        if (!changeSummary.trim()) setChangeSummary('Cleaned & formatted code structure');
                        showToast(`Formatted (${res.subsection_count} subsections detected) — review and Save Section`, 'ok');
                      }
                    } catch (err) {
                      showToast(err.message, 'error');
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  Clean &amp; Format Text
                </BusyButton>
                <BusyButton
                  type="button"
                  className="btn sm"
                  busy={busy || !body.trim()}
                  onClick={handleSplit}
                >
                  Auto-Split Into Sub-Sections
                </BusyButton>
              </div>
            </div>
            {previewMode ? (
              <div style={{ border: '1px solid var(--cd-slate-300)', borderRadius: 6, padding: '1rem 1.25rem', background: 'var(--cd-white)', minHeight: 220 }}>
                {body.trim() ? (
                  <StructuredCodeBody
                    text={body}
                    sectionMap={allSectionsMap}
                    currentSectionId={section.id}
                    onSelectSection={() => {}}
                  />
                ) : (
                  <p className="muted" style={{ margin: 0 }}>No body text yet.</p>
                )}
              </div>
            ) : (
              <textarea
                id="sectioneditor-codified-text"
                ref={taRef}
                rows={12}
                placeholder="Enter full codified ordinance text here..."
                name="body" value={body}
                onChange={(e) => setBody(e.target.value)}
              />
            )}
          </div>

          {imgModalOpen && (
            <ModalDialog className="modal-backdrop" ariaLabel="Insert Image into City Code" onClose={() => setImgModalOpen(false)}>
              <div className="modal-card" style={{ maxWidth: 520, width: '94vw' }}>
                <div className="between" style={{ marginBottom: '.65rem' }}>
                  <h2 style={{ margin: 0 }}>Insert Image / Diagram</h2>
                  <button type="button" className="btn sm" onClick={() => setImgModalOpen(false)}>Close</button>
                </div>
                <div className="field" style={{ marginBottom: '.65rem' }}>
                  <label htmlFor="code-img-alt">Alternative (Alt) Text (required)</label>
                  <input aria-required="true"
                    id="code-img-alt"
                    placeholder="Describe the diagram, map, or table for screen readers..."
                    value={imgAlt}
                    onChange={(e) => setImgAlt(e.target.value)}
                  />
                </div>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="code-img-caption">Caption (optional)</label>
                  <input
                    id="code-img-caption"
                    placeholder="e.g. Figure 1: R-1 Residential Setback Diagram"
                    value={imgCaption}
                    onChange={(e) => setImgCaption(e.target.value)}
                  />
                </div>
                <div style={{ padding: '.75rem', background: 'var(--cd-slate-50)', borderRadius: 6, border: '1px solid var(--cd-slate-200)', marginBottom: '.75rem' }}>
                  <strong style={{ display: 'block', marginBottom: '.4rem', fontSize: '.9rem' }}>Upload Image File (PNG, JPEG, GIF, WEBP)</strong>
                  <div className="row" style={{ alignItems: 'center' }}>
                    <input
                      aria-label="Upload image file"
                      type="file"
                      accept="image/png,image/jpeg,image/gif,image/webp"
                      style={{ flex: 1, width: 'auto' }}
                      onChange={(e) => setImgFile(e.target.files?.[0] || null)}
                    />
                    <BusyButton type="button" className="btn sm primary" busy={imgBusy} onClick={handleUploadImage}>
                      {imgBusy ? 'Uploading…' : 'Upload & Insert'}
                    </BusyButton>
                  </div>
                </div>
                <div style={{ padding: '.75rem', background: 'var(--cd-slate-50)', borderRadius: 6, border: '1px solid var(--cd-slate-200)' }}>
                  <strong style={{ display: 'block', marginBottom: '.4rem', fontSize: '.9rem' }}>Or Use an Image Already on This Site</strong>
                  <div className="row" style={{ alignItems: 'center' }}>
                    <label className="labelled-field">
                      <span>Image URL</span>
                      <input
                        aria-label="Image URL"
                        placeholder="/api/gallery/..."
                        value={imgUrlInput}
                        onChange={(e) => setImgUrlInput(e.target.value)}
                      />
                    </label>
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() => {
                        const clean = imgUrlInput.trim();
                        if (!clean.startsWith('/') || !safeHttpUrl(clean)) {
                          setImgErr('Use an image stored on this site (an address starting with /). To use a picture from elsewhere, upload it above.');
                          return;
                        }
                        if (!imgAlt.trim()) {
                          setImgErr('Alternative (Alt) Text is required for accessibility.');
                          return;
                        }
                        insertImageMarkdown(clean, imgAlt, imgCaption);
                      }}
                    >
                      Insert URL
                    </button>
                  </div>
                </div>
                {imgErr && <div className="error-msg" role="alert" style={{ marginTop: '.5rem' }}>{imgErr}</div>}
              </div>
            </ModalDialog>
          )}

          <div className="row" style={{ marginBottom: '.85rem', alignItems: 'center' }}>
            <div className="field" style={{ flex: 2, minWidth: '220px' }}>
              <label htmlFor="sectioneditor-amendment-change-summary-for">Amendment / Change Summary (for revision log)</label>
              <input id="sectioneditor-amendment-change-summary-for" placeholder="e.g. Updated setback table per Ord. 2026-01" name="change_summary" value={changeSummary} onChange={(e) => setChangeSummary(e.target.value)} />
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer' }}>
              <input type="checkbox" style={{ width: 'auto' }} checked={published} onChange={(e) => setPublished(e.target.checked)} />
              <span>Published in Public City Code</span>
            </label>
          </div>

          {notices.length > 0 && (
            <div role="status" className="code-lib-notice" style={{ marginBottom: '.75rem' }}>
              <strong>Check the text against the PDF:</strong>
              <ul style={{ margin: '.25rem 0 0', paddingLeft: '1.2rem' }}>
                {notices.map((n, i) => <li key={i}>{n}</li>)}
              </ul>
            </div>
          )}
          {saveWarnings.length > 0 && (
            <div role="status" className="code-lib-notice" style={{ marginBottom: '.75rem' }}>
              <strong>Saved, but check these:</strong>
              <ul style={{ margin: '.25rem 0 0', paddingLeft: '1.2rem' }}>
                {saveWarnings.map((w) => <li key={w}>{w}</li>)}
              </ul>
            </div>
          )}
          <FormError error={fieldError} />
          {saveErr && (
            <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
              {saveErr.message}
              {saveErr.stale && onReload && (
                <div style={{ marginTop: '.4rem' }}>
                  <button type="button" className="btn sm" onClick={reloadSection}>Reload Section</button>
                </div>
              )}
            </div>
          )}

          <div className="between">
            <BusyButton type="submit" className="btn primary" busy={busy}>Save Section</BusyButton>
            <div className="actions">
              <BusyButton
                type="button"
                className="btn sm"
                busy={busy}
                onClick={handleExtract}
              >
                Import Text from PDF (OCR fallback)
              </BusyButton>
              <input
                id={`sec-pdf-up-${section.id}`}
                type="file"
                accept="application/pdf,.pdf"
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = '';
                  if (f) handlePdfUpload(f);
                }}
              />
              <BusyButton type="button" className="btn sm" busy={busy} onClick={() => document.getElementById(`sec-pdf-up-${section.id}`)?.click()}>
                Upload &amp; Auto-Extract PDF
              </BusyButton>
            </div>
          </div>
        </form>
      </div>

      <div className="card">
        <h2>City Code Revision History</h2>
        {revisionsErr ? (
          <div className="error-msg" role="alert">
            {revisionsErr}{' '}
            <button type="button" className="btn sm" onClick={loadRevisions}>Try again</button>
          </div>
        ) : !revisions.length ? (
          <p className="muted">No revisions recorded yet.</p>
        ) : (
          <div role="region" tabIndex={0} aria-label="City Code Revision History" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="City Code Revision History">
            <thead>
              <tr><th scope="col">Date</th><th scope="col">Ordinance</th><th scope="col">Effective</th><th scope="col">Summary</th><th scope="col">Edited By</th></tr>
            </thead>
            <tbody>
              {revisions.map(r => (
                <tr key={r.id}>
                  <td className="muted">{formatDate(r.created_at)}</td>
                  <td>{r.ordinance_number || '—'}</td>
                  <td>{formatDateOnly(r.effective_date, '—')}</td>
                  <td>
                    <div>{r.change_summary}</div>
                    {(r.previous_body || r.new_body) && (
                      <details style={{ marginTop: '.25rem', fontSize: '.82rem' }}>
                        <summary style={{ cursor: 'pointer', color: 'var(--cd-blue-700)' }}>View Snapshot</summary>
                        <div style={{ whiteSpace: 'pre-wrap', background: 'var(--cd-slate-50)', padding: '.45rem', borderRadius: '4px', marginTop: '.25rem', maxHeight: '180px', overflowY: 'auto' }}>
                          {r.new_body || r.previous_body}
                        </div>
                      </details>
                    )}
                  </td>
                  <td>{r.edited_by || '—'}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          </div>
        )}
      </div>
      {overrideDialog}
    </section>
  );
}

export function PreviewTreeNode({
  node,
  path,
  onUpdateNode,
  onFlattenChildren,
  onRemoveChild,
}) {
  const children = node.children || [];
  return (
    <div style={{ borderLeft: path.length > 2 ? '2px solid var(--cd-slate-300)' : 'none', paddingLeft: path.length > 2 ? '.65rem' : 0, marginTop: '.3rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '.4rem', flexWrap: 'wrap', fontSize: '.85rem' }}>
        <input
          aria-label="Preview section number"
          style={{ width: '92px', padding: '.2rem .35rem', fontSize: '.82rem', fontWeight: 600 }}
          value={node.section_number}
          onChange={(e) => onUpdateNode(path, 'section_number', e.target.value)}
        />
        <input
          aria-label="Preview section title"
          style={{ flex: 1, minWidth: '170px', padding: '.2rem .4rem', fontSize: '.82rem' }}
          value={node.title}
          onChange={(e) => onUpdateNode(path, 'title', e.target.value)}
        />
        <span className="muted" style={{ fontSize: '.76rem' }}>
          {children.length > 0 ? `${children.length} sub-sections` : `${node.subsection_count || 0} inline subs`}
          {node.ordinance_ref ? ` · ${node.ordinance_ref}` : ''}
        </span>
        {children.length > 0 && (
          <button type="button" className="btn sm" onClick={() => onFlattenChildren(path)}>
            Flatten into 1 Doc
          </button>
        )}
        {onRemoveChild && path.length > 2 && (
          <button type="button" className="btn sm danger" aria-label={`Remove subsection ${path.join('.')}`} onClick={() => onRemoveChild(path)}>
            Remove
          </button>
        )}
      </div>
      {node.body_preview && !children.length && (
        <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: '.78rem', margin: '.25rem 0', background: 'var(--cd-slate-50)', padding: '.35rem .5rem', borderRadius: 4, maxHeight: 110, overflowY: 'auto' }}>
          {node.body_preview}
        </pre>
      )}
      {children.length > 0 && (
        <div style={{ marginTop: '.25rem' }}>
          {children.map((child, idx) => (
            <PreviewTreeNode
              key={idx}
              node={child}
              path={[...path, idx]}
              onUpdateNode={onUpdateNode}
              onFlattenChildren={onFlattenChildren}
              onRemoveChild={onRemoveChild}
            />
          ))}
        </div>
      )}
    </div>
  );
}

