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
import { api } from '../../core/api.js';
import { scrollBehavior } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import AgendaQuickGuideModal from './AgendaQuickGuideModal.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { focusElement, useViewFocus } from '../../core/useViewFocus.js';
import { usePdfUpload } from '../../core/usePdfUpload.js';
import { warnUploadCheck } from '../../core/warnPdf.js';
import { agendaReturn } from './agendaReturn.js';
import MySubmissions from './council/MySubmissions.jsx';
import ProposalAttachments from './council/ProposalAttachments.jsx';
import ProposalFields from './council/ProposalFields.jsx';
import { describeFailures, uploadFiles } from './council/proposalFiles.js';
import { fieldsToPayload, toPayload } from './council/proposalFields.js';
import useProposalDraft from './council/useProposalDraft.js';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../core/types.js';
import type { FormMessage, Submission, SubmissionDoc, TargetAgenda, UploadCheck } from './types.js';

interface CouncilPageProps {
  me?: UserPayload | null;
  onNavigate?: (hash: string) => void;
  /** Opened from the staff's Submission Backlog, which it leads back to. */
  staffView?: boolean;
}

export default function CouncilPage({ me = null, onNavigate, staffView = false }: CouncilPageProps) {
  const [guideOpen, setGuideOpen] = useState(false);
  const [targets, setTargets] = useState<TargetAgenda[]>([]);
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const draft = useProposalDraft();
  const { editing, setEditing, fields, setField, queuedFiles, setQueuedFiles, reset: resetForm } = draft;
  const editingId = editing?.id ?? null;
  const [loaded, setLoaded] = useState(false);
  const [loadErr, setLoadErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<FormMessage>({ text: '', isError: false });
  const showToast = useToast();
  const { uploadFile, overrideDialog } = usePdfUpload(me);
  const warnStored = (check: UploadCheck | null | undefined, file: File) => warnUploadCheck(check, file, showToast);
  const formHeadingRef = useViewFocus(editingId);
  usePageTitle(editing ? `Edit proposal: ${editing.title}` : staffView ? 'Propose Agenda Item' : '');
  const titleRef = useRef<HTMLHeadingElement>(null);

  // The shell sees one section in the backlog and this form, so it does not move focus between them.
  useEffect(() => {
    if (!staffView) return undefined;
    focusElement(titleRef.current);
    return () => { agendaReturn.id = 0; };
  }, [staffView]);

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
    const prevent = (e: DragEvent) => {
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

  const uploadSubmissionFiles = async (subId: number, files: FileList | null) => {
    const list = Array.from(files || []);
    if (!list.length) return;
    const failed = await uploadFiles(uploadFile, subId, list, warnStored);
    if (failed.length < list.length) showToast(`Uploaded ${list.length - failed.length} attachment(s)`, 'ok');
    if (failed.length) showToast(`Not uploaded: ${describeFailures(failed)}`, 'error');
    await loadData();
  };

  const removeFile = async (submission: Submission, doc: SubmissionDoc, restore: () => void) => {
    if (!(await confirmAction(`Remove "${doc.filename}" from "${submission.title}"?`))) return;
    try {
      await api(`/api/agendas/council/submissions/${submission.id}/documents/${doc.id}`, { method: 'DELETE' });
      showToast(`Removed "${doc.filename}"`, 'ok');
      await loadData();
      restore();
    } catch (err) {
      // What a failed request or upload throws is an Error.
      showToast((err as Error).message, 'error');
    }
  };

  const startEdit = (s: Submission) => {
    draft.edit(s);
    setMsg({ text: '', isError: false });
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  };

  const deleteSubmission = async (s: Submission, restore: () => void) => {
    if (!(await confirmAction(`Delete pending submission "${s.title}"?`))) return;
    try {
      await api(`/api/agendas/council/submissions/${s.id}`, { method: 'DELETE' });
      if (editingId === s.id) resetForm();
      showToast('Submission deleted', 'ok');
      await loadData();
      announce(`Deleted ${s.title}`);
      restore();
    } catch (err) {
      showToast((err as Error).message, 'error');
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setMsg({ text: '', isError: false });
    setBusy(true);
    try {
      const payload = fieldsToPayload(fields);
      let current = editing;
      if (!current) {
        current = await api('/api/agendas/council/submissions', { method: 'POST', body: JSON.stringify(payload) });
      } else {
        const saved = toPayload(current);
        // The names below come from a payload of the same shape.
        const changed = Object.fromEntries(Object.entries(payload).filter(([name, value]) => value !== saved[name as keyof typeof saved]));
        if (Object.keys(changed).length) {
          await api(`/api/agendas/council/submissions/${current.id}`, { method: 'PATCH', body: JSON.stringify(changed) });
        }
      }
      // By now this is the proposal being edited, or the one just made.
      const failed = await uploadFiles(uploadFile, current!.id, queuedFiles, warnStored);
      if (failed.length) {
        // The item itself is saved: keep it open so trying again only sends the missing files.
        setEditing({ ...current!, ...payload });
        setQueuedFiles(failed.map((f) => f.file));
        setMsg({ text: `The item was saved, but these attachments were not uploaded: ${describeFailures(failed)}. Remove them or save again to retry.`, isError: true });
      } else {
        resetForm();
        setMsg({ text: editing ? 'Proposed agenda item updated.' : 'Agenda item submitted for staff review.', isError: false });
        showToast(editing ? 'Submission updated' : 'Submitted to staff', 'ok');
      }
      loadData().catch((err) => showToast(err.message, 'error'));
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true, error: err });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section id="section-council">
      <div className="between wraps-head">
        <h1 ref={titleRef} className="flush">Propose Agenda Item</h1>
        <div className="actions">
          {onNavigate && staffView && (
            <button type="button" className="btn sm" onClick={() => onNavigate('#agendas/queue')}>
              &larr; Back to Proposals
            </button>
          )}
          {onNavigate && !staffView && (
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
          <ProposalFields fields={fields} setField={setField} editing={editing} targets={targets} />
          <ProposalAttachments queuedFiles={queuedFiles} setQueuedFiles={setQueuedFiles} />
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy}>{editingId !== null ? 'Save Changes' : 'Submit Item'}</BusyButton>
            {editingId !== null && (
              <button type="button" className="btn" onClick={() => { resetForm(); setMsg({ text: '', isError: false }); }}>
                Cancel Edit
              </button>
            )}
          </div>
          {msg.text && !msg.isError && <div className="ok-msg">{msg.text}</div>}
          <FormError
            error={msg.isError ? (msg.error || msg.text) : null}
            fields={{ title: 'cs-title', section: 'cs-section', target_agenda_id: 'cs-target-agenda', target_date: 'cs-target-date', target_note: 'cs-target-note', recommended_motion: 'cs-motion', fiscal_impact: 'cs-fiscal', description: 'cs-desc' }}
          />
        </form>
      </div>

      <MySubmissions
        submissions={submissions}
        loaded={loaded}
        loadErr={loadErr}
        onRetry={() => { setLoadErr(''); loadFirst(); }}
        uploadSubmissionFiles={uploadSubmissionFiles}
        showToast={showToast}
        removeFile={removeFile}
        onEdit={startEdit}
        onDelete={deleteSubmission}
      />
    </section>
  );
}
