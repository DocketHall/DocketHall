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
import StatusBadge from '../../core/StatusBadge.jsx';
import { api, formatSize } from '../../core/api.js';
import { scrollBehavior } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import AgendaQuickGuideModal from './AgendaQuickGuideModal.jsx';
import LoadError from '../../core/LoadError.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import { usePdfUpload } from '../../core/usePdfUpload.js';
import { warnUploadCheck } from '../../core/warnPdf.js';
import RowActions from '../../core/RowActions.jsx';
import SubmissionFileLink from './list/SubmissionFileLink.jsx';

async function uploadFiles(uploadFile, subId, files, onStored) {
  const failed = [];
  for (const file of files) {
    try {
      const stored = await uploadFile(`/api/agendas/council/submissions/${subId}/documents`, file);
      onStored(stored?.upload_check, file);
    } catch (err) {
      failed.push({ file, message: err.message });
    }
  }
  return failed;
}

const describeFailures = (failed) => failed.map((f) => `"${f.file.name}" (${f.message})`).join(', ');

/** Staff may have declined the proposal, or removed the agenda item made from it. */
const takesFiles = (s) => s.status !== 'declined' && !s.item_removed;

function decisionText(s) {
  if (s.item_removed) return 'Staff removed the agenda item made from this proposal. To bring it back, ask the clerk or submit a new proposal.';
  if (s.status === 'declined') return s.review_note || 'Staff gave no reason';
  return s.review_note || (s.accepted_agenda_title ? `Added to ${s.accepted_agenda_title}` : 'Awaiting staff review');
}

/** A submission's fields in the form they are sent. */
function toPayload(s) {
  return {
    title: (s.title || '').trim(),
    description: (s.description || '').trim(),
    section: (s.section || '').trim(),
    recommended_motion: (s.recommended_motion || '').trim(),
    fiscal_impact: (s.fiscal_impact || '').trim(),
    target_agenda_id: s.target_agenda_id ? Number(s.target_agenda_id) : null,
    target_date: s.target_date || null,
    target_note: (s.target_note || '').trim(),
  };
}

export default function CouncilPage({ me = null, onNavigate }) {
  const [guideOpen, setGuideOpen] = useState(false);
  const [targets, setTargets] = useState([]);
  const [submissions, setSubmissions] = useState([]);
  const [editing, setEditing] = useState(null);
  const editingId = editing?.id ?? null;
  const [loaded, setLoaded] = useState(false);
  const [loadErr, setLoadErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState('');
  const [section, setSection] = useState('');
  const [targetAgendaId, setTargetAgendaId] = useState('');
  const [targetDate, setTargetDate] = useState('');
  const [targetNote, setTargetNote] = useState('');
  const [motion, setMotion] = useState('');
  const [fiscal, setFiscal] = useState('');
  const [description, setDescription] = useState('');
  const [queuedFiles, setQueuedFiles] = useState([]);
  const [dropActive, setDropActive] = useState(false);
  const [dragRowId, setDragRowId] = useState(null);
  const [msg, setMsg] = useState(/** @type {import('./types.js').FormMessage} */ ({ text: '', isError: false }));
  const fileInputRef = useRef(null);
  const showToast = useToast();
  const { uploadFile, overrideDialog } = usePdfUpload(me);
  const warnStored = (check, file) => warnUploadCheck(check, file, showToast);
  const formHeadingRef = useViewFocus(editingId);
  usePageTitle(editing ? `Edit proposal: ${editing.title}` : '');

  const loadData = useCallback(async () => {
    const [tgts, subs] = await Promise.all([
      api('/api/agendas/council/targets'),
      api('/api/agendas/council/submissions'),
    ]);
    setTargets(Array.isArray(tgts) ? tgts : []);
    setSubmissions(Array.isArray(subs) ? subs : []);
    setLoaded(true);
    setLoadErr('');
  }, []);

  const loadFirst = useCallback(() => loadData().catch((e) => setLoadErr(e.message || 'Submissions could not be loaded.')), [loadData]);

  useEffect(() => {
    loadFirst();
  }, [loadFirst]);

  useEffect(() => {
    const onAiAction = () => { loadData().catch(() => {}); }; // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadData]);

  useEffect(() => {
    const prevent = (e) => {
      if (e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files')) {
        e.preventDefault();
      }
    };
    window.addEventListener('dragover', prevent);
    window.addEventListener('drop', prevent);
    return () => {
      window.removeEventListener('dragover', prevent);
      window.removeEventListener('drop', prevent);
    };
  }, []);

  const uploadSubmissionFiles = async (subId, files) => {
    const list = Array.from(files || []);
    if (!list.length) return;
    const failed = await uploadFiles(uploadFile, subId, list, warnStored);
    if (failed.length < list.length) showToast(`Uploaded ${list.length - failed.length} attachment(s)`, 'ok');
    if (failed.length) showToast(`Not uploaded: ${describeFailures(failed)}`, 'error');
    await loadData();
  };

  const removeFile = async (submission, doc, restore) => {
    if (!(await confirmAction(`Remove "${doc.filename}" from "${submission.title}"?`))) return;
    try {
      await api(`/api/agendas/council/submissions/${submission.id}/documents/${doc.id}`, { method: 'DELETE' });
      showToast(`Removed "${doc.filename}"`, 'ok');
      await loadData();
      restore();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const resetForm = () => {
    setEditing(null);
    setTitle('');
    setSection('');
    setTargetAgendaId('');
    setTargetDate('');
    setTargetNote('');
    setMotion('');
    setFiscal('');
    setDescription('');
    setQueuedFiles([]);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (busy) return;
    setMsg({ text: '', isError: false });
    setBusy(true);
    try {
      const payload = toPayload({
        title,
        description,
        section,
        recommended_motion: motion,
        fiscal_impact: fiscal,
        target_agenda_id: targetAgendaId,
        target_date: targetDate,
        target_note: targetNote,
      });
      let current = editing;
      if (!current) {
        current = await api('/api/agendas/council/submissions', { method: 'POST', body: JSON.stringify(payload) });
      } else {
        const saved = toPayload(current);
        const changed = Object.fromEntries(Object.entries(payload).filter(([name, value]) => value !== saved[name]));
        if (Object.keys(changed).length) {
          await api(`/api/agendas/council/submissions/${current.id}`, { method: 'PATCH', body: JSON.stringify(changed) });
        }
      }
      const failed = await uploadFiles(uploadFile, current.id, queuedFiles, warnStored);
      if (failed.length) {
        // The item itself is saved: keep it open so trying again only sends the missing files.
        setEditing({ ...current, ...payload });
        setQueuedFiles(failed.map((f) => f.file));
        setMsg({ text: `The item was saved, but these attachments were not uploaded: ${describeFailures(failed)}. Remove them or save again to retry.`, isError: true });
      } else {
        resetForm();
        setMsg({ text: editing ? 'Proposed agenda item updated.' : 'Agenda item submitted for staff review.', isError: false });
        showToast(editing ? 'Submission updated' : 'Submitted to staff', 'ok');
      }
      loadData().catch((err) => showToast(err.message, 'error'));
    } catch (err) {
      setMsg({ text: err.message, isError: true, error: err });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section id="section-council">
      <div className="between wraps-head">
        <h1 className="flush">Propose Agenda Item</h1>
        <div className="actions">
          {onNavigate && (
            <button type="button" className="btn sm" onClick={() => onNavigate('#finalized-agendas')}>
              View Finalized Agendas &rarr;
            </button>
          )}
          <button type="button" className="btn sm" onClick={() => setGuideOpen(true)}>
            Clerk &amp; Council Quick Guide
          </button>
        </div>
      </div>
      {overrideDialog}
      <AgendaQuickGuideModal open={guideOpen} onClose={() => setGuideOpen(false)} />

      <div className="card">
        <h2 ref={formHeadingRef} tabIndex={-1}>{editingId !== null ? 'Edit Proposed Agenda Item' : 'Submit an Agenda Item'}</h2>
        <p className="muted flush-top">
          Propose an item for an upcoming agenda. Staff will review and assign it to an agenda.
        </p>
        <form id="council-submit-form" onSubmit={handleSubmit}>
          <div className="row gap-below">
            <div className="field field-main">
              <label htmlFor="cs-title">Item Title (required)</label>
              <input id="cs-title" required placeholder="e.g. Resolution Supporting Park Trail Grant" value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div className="field field-sm">
              <label htmlFor="cs-section">Suggested Section (optional)</label>
              <input id="cs-section" placeholder="e.g. New Business" value={section} onChange={(e) => setSection(e.target.value)} />
            </div>
          </div>
          <div className="row gap-below">
            <div className="field field-md">
              <label htmlFor="cs-target-agenda">Requested Agenda (optional)</label>
              <select id="cs-target-agenda" value={targetAgendaId} onChange={(e) => setTargetAgendaId(e.target.value)}>
                <option value="">Any upcoming agenda</option>
                {editing?.target_agenda_id && !targets.some(a => a.id === editing.target_agenda_id) && (
                  <option value={editing.target_agenda_id}>{editing.target_agenda_title || 'Previously requested agenda'} (no longer open)</option>
                )}
                {targets.map(a => (
                  <option key={a.id} value={a.id}>{a.meeting_date ? `${a.title} (${a.meeting_date})` : a.title}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="cs-target-date">Requested Meeting Date (optional)</label>
              <input id="cs-target-date" type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} />
            </div>
            <div className="field field-md">
              <label htmlFor="cs-target-note">Timing Note (optional)</label>
              <input id="cs-target-note" placeholder="e.g. Next City Council meeting" value={targetNote} onChange={(e) => setTargetNote(e.target.value)} />
            </div>
          </div>
          <div className="row gap-below">
            <div className="field field-md">
              <label htmlFor="cs-motion">Recommended Motion (optional)</label>
              <input id="cs-motion" placeholder="e.g. Move to approve..." value={motion} onChange={(e) => setMotion(e.target.value)} />
            </div>
            <div className="field field-md">
              <label htmlFor="cs-fiscal">Fiscal Impact (optional)</label>
              <input id="cs-fiscal" placeholder="e.g. None / $5,000" value={fiscal} onChange={(e) => setFiscal(e.target.value)} />
            </div>
          </div>
          <div className="field gap-below">
            <label htmlFor="cs-desc">Description / Background</label>
            <textarea id="cs-desc" rows={3} placeholder="e.g., Why this item is needed, who it affects, and any background for the council packet..." value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="field gap-below">
            <label id="cs-files-label" htmlFor="cs-files">Attachments (optional &mdash; PDF, Word, Excel, PowerPoint, Image, Text)</label>
            <div
              id="cs-drop-zone"
              className={`drop-zone${dropActive ? ' file-drag-over' : ''}`}
              role="button"
              tabIndex={0}
              aria-labelledby="cs-files-label cs-drop-zone"
              onClick={() => fileInputRef.current?.click()}
              onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileInputRef.current?.click(); } }}
              onDragOver={(e) => { e.preventDefault(); setDropActive(true); }}
              onDragLeave={() => setDropActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDropActive(false);
                const files = Array.from(e.dataTransfer?.files || []);
                if (files.length) setQueuedFiles(prev => [...prev, ...files]);
              }}
            >
              Drag &amp; drop files here, or click to select attachments
            </div>
            <input
              id="cs-files"
              ref={fileInputRef}
              type="file"
              multiple
              className="sr-only"
              tabIndex={-1}
              onChange={(e) => {
                const files = Array.from(e.target.files || []);
                if (files.length) setQueuedFiles(prev => [...prev, ...files]);
                e.target.value = '';
              }}
            />
            {queuedFiles.length > 0 && (
              <div id="cs-file-list" className="cluster gap-above-sm">
                {queuedFiles.map((f, idx) => (
                  <span key={`${f.name}-${idx}`} className="badge neutral icon-label">
                    <span>{f.name} ({formatSize(f.size)})</span>
                    <button
                      type="button"
                      aria-label={`Remove ${f.name}`}
                      className="icon-button"
                      data-focus-group="queued-file"
                      onClick={(e) => {
                        const restore = holdFocus(e.currentTarget);
                        setQueuedFiles(prev => prev.filter((_, i) => i !== idx));
                        restore();
                      }}
                    >
                      &times;
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy}>{editingId !== null ? 'Save Changes' : 'Submit Item'}</BusyButton>
            {editingId !== null && (
              <button type="button" className="btn" onClick={() => { resetForm(); setMsg({ text: '', isError: false }); }}>
                Cancel Edit
              </button>
            )}
          </div>
          {msg.text && !msg.isError && <div className="ok-msg" role="status">{msg.text}</div>}
          <FormError
            error={msg.isError ? (msg.error || msg.text) : null}
            fields={{ title: 'cs-title', section: 'cs-section', target_agenda_id: 'cs-target-agenda', target_date: 'cs-target-date', target_note: 'cs-target-note', recommended_motion: 'cs-motion', fiscal_impact: 'cs-fiscal', description: 'cs-desc' }}
          />
        </form>
      </div>

      <div className="card">
        <h2>My Submissions</h2>
        <div role="region" tabIndex={0} aria-label="My Submissions" className="scroll-x">
        <DataTable aria-label="My Submissions">
          <thead>
            <tr><th scope="col">Title</th><th scope="col">Requested</th><th scope="col">Status</th><th scope="col">Attachments &amp; Notes</th></tr>
          </thead>
          <tbody>
            {!loaded ? (
              <tr><td colSpan={4} className="muted">{loadErr ? <LoadError message={loadErr} onRetry={() => { setLoadErr(''); loadFirst(); }} /> : <span role="status">Loading…</span>}</td></tr>
            ) : !submissions.length ? (
              <tr><td colSpan={4} className="muted">No submissions yet.</td></tr>
            ) : submissions.map(s => {
              const reqText = s.target_agenda_title || s.target_date || s.target_note || 'Any upcoming agenda';
              const docs = Array.isArray(s.documents) ? s.documents : [];
              return (
                <tr
                  key={s.id}
                  style={dragRowId === s.id ? { background: 'var(--cd-blue-50)' } : undefined}
                  onDragOver={(e) => {
                    if (takesFiles(s) && Array.from(e.dataTransfer?.types || []).includes('Files')) {
                      e.preventDefault();
                      setDragRowId(s.id);
                    }
                  }}
                  onDragLeave={() => { if (dragRowId === s.id) setDragRowId(null); }}
                  onDrop={async (e) => {
                    if (takesFiles(s) && e.dataTransfer?.files?.length) {
                      e.preventDefault();
                      setDragRowId(null);
                      try {
                        await uploadSubmissionFiles(s.id, e.dataTransfer.files);
                      } catch (err) {
                        showToast(err.message, 'error');
                      }
                    }
                  }}
                >
                  <td>{s.title}</td>
                  <td>{reqText}</td>
                  <td>{s.item_removed ? <span className="badge disabled">Item removed</span> : <StatusBadge status={s.status} />}</td>
                  <td>
                    <div className="muted" style={{ fontSize: '.85rem', marginBottom: docs.length ? '.35rem' : 0 }}>
                      {decisionText(s)}
                    </div>
                    {docs.length > 0 && (
                      <ul className="indented-list small-text">
                        {docs.map(d => (
                          <li key={d.id}>
                            <SubmissionFileLink submissionId={s.id} file={d} />
                            {' '}
                            <span className={d.approval_status === 'approved' ? 'badge active' : (d.approval_status === 'declined' ? 'badge disabled' : 'badge draft')}>
                              {d.approval_status === 'pending' ? 'Pending staff approval' : d.approval_status}
                            </span>
                            {d.approval_status === 'declined' && d.review_note && ` Reason: ${d.review_note}`}
                            {s.status === 'pending' && (
                              <>
                                {' '}
                                <button
                                  type="button"
                                  className="btn sm danger"
                                  aria-label={`Remove ${d.filename} from ${s.title}`}
                                  data-focus-group="my-submission-file"
                                  onClick={(e) => removeFile(s, d, holdFocus(e.currentTarget))}
                                >
                                  Remove
                                </button>
                              </>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                    {takesFiles(s) && (
                          <input
                            id={`sub-file-inp-${s.id}`}
                            type="file"
                            multiple
                            hidden
                            onChange={async (e) => {
                              try {
                                await uploadSubmissionFiles(s.id, e.target.files);
                              } catch (err) {
                                showToast(err.message, 'error');
                              } finally {
                                e.target.value = '';
                              }
                            }}
                          />
                    )}
                    <RowActions label={`More actions for submission ${s.title || s.id}`} focusGroup="my-submission">
                      {s.status === 'pending' && (
                        <>
                          <button
                            type="button"
                            className="btn sm"
                            aria-label={`Edit submission ${s.title}`}
                            data-focus-key={`submission-edit-${s.id}`}
                            onClick={() => {
                              setEditing(s);
                              setTitle(s.title || '');
                              setSection(s.section || '');
                              setTargetAgendaId(s.target_agenda_id ? String(s.target_agenda_id) : '');
                              setTargetDate(s.target_date || '');
                              setTargetNote(s.target_note || '');
                              setMotion(s.recommended_motion || '');
                              setFiscal(s.fiscal_impact || '');
                              setDescription(s.description || '');
                              setQueuedFiles([]);
                              setMsg({ text: '', isError: false });
                              window.scrollTo({ top: 0, behavior: scrollBehavior() });
                            }}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Delete submission ${s.title}`}
                            data-focus-group="my-submission"
                            onClick={async (e) => {
                              const restore = holdFocus(e.currentTarget);
                              if (!(await confirmAction(`Delete pending submission "${s.title}"?`))) return;
                              try {
                                await api(`/api/agendas/council/submissions/${s.id}`, { method: 'DELETE' });
                                if (editingId === s.id) resetForm();
                                showToast('Submission deleted', 'ok');
                                await loadData();
                                announce(`Deleted ${s.title}`);
                                restore();
                              } catch (err) {
                                showToast(err.message, 'error');
                              }
                            }}
                          >
                            Delete
                          </button>
                        </>
                      )}
                      {takesFiles(s) && (
                          <button
                            type="button"
                            className="btn sm"
                            aria-label={`Add Attachment (or drop on row): ${s.title || `submission ${s.id}`}`}
                            onClick={() => document.getElementById(`sub-file-inp-${s.id}`)?.click()}
                          >
                            + Add Attachment (or drop on row)
                          </button>
                      )}
                    </RowActions>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </DataTable>
        </div>
      </div>
    </section>
  );
}
