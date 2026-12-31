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

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { listOf, refresh, together } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import { api } from '../../core/api.js';
import { scrollBehavior } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import AgendaQuickGuideModal from './AgendaQuickGuideModal.jsx';
import { announce } from '../../core/announce.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { focusElement, useViewFocus } from '../../core/useViewFocus.js';
import { nameFailed, sendEach } from '../../core/sendEach.js';
import { uploadFile } from '../../core/uploadFile.js';
import { warnUploadCheck } from '../../core/warnPdf.js';
import { agendaReturn } from './agendaReturn.js';
import MySubmissions from './council/MySubmissions.jsx';
import ProposalForm from './council/ProposalForm.jsx';
import type { OpenProposal } from './council/ProposalForm.jsx';
import type { EditedSubmission, Submission, SubmissionDoc, UploadCheck } from './types.js';
import { counted } from '../../core/words.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import type {
  CouncilSubmissionDetailOut,
  CouncilTargetAgendaOut,
  SubmittedDocumentOut,
} from '../../core/apiTypes/index.js';

const SAID = { fallback: 'Submissions could not be loaded.' };

interface CouncilPageProps {
  onNavigate?: (hash: string) => void;
  /** Opened from the staff's Proposals, which it leads back to. */
  staffView?: boolean;
}

export default function CouncilPage({ onNavigate, staffView = false }: CouncilPageProps) {
  const [guideOpen, setGuideOpen] = useState(false);
  const targets = useApi<CouncilTargetAgendaOut[]>('/api/agendas/council/targets', SAID);
  const mine = useApi<CouncilSubmissionDetailOut[]>('/api/agendas/council/submissions?mine=true', SAID);
  const { error: loadError, reload } = together(targets, mine);
  const loaded = Boolean(targets.data && mine.data);
  const submissions = listOf(mine.data);
  const undecided = useMemo(() => submissions.filter((s) => s.status === 'pending'), [submissions]);
  const [proposal, setProposal] = useState<OpenProposal>({ turn: 0, editing: null, files: [], message: '' });
  const { editing } = proposal;
  const editingId = editing?.id ?? null;
  const openForm = (next: EditedSubmission | null, message = '') => (
    setProposal(({ turn }) => ({ turn: turn + 1, editing: next, files: [], message }))
  );
  const showToast = useToast();
  const sendFiles = (subId: number, files: File[]) => sendEach(files, async (file) => {
    const stored: { upload_check?: UploadCheck | null } | null = await uploadFile<SubmittedDocumentOut>(`/api/agendas/council/submissions/${subId}/documents`, file);
    warnUploadCheck(stored?.upload_check, file, showToast);
  });
  const formHeadingRef = useViewFocus(editingId);
  usePageTitle(editing ? `Edit proposal: ${editing.title}` : staffView ? 'Propose Agenda Item' : '');
  const titleRef = useRef<HTMLHeadingElement>(null);

  // The shell sees one section in the backlog and this form, so it does not move focus between them.
  useEffect(() => {
    if (!staffView) return undefined;
    focusElement(titleRef.current);
    return () => { agendaReturn.id = 0; };
  }, [staffView]);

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

  const uploadSubmissionFiles = async (subId: number, files: FileList | File[] | null) => {
    const list = Array.from(files || []);
    if (!list.length) return;
    const failed = await sendFiles(subId, list);
    if (failed.length < list.length) showToast(`Uploaded ${counted(list.length - failed.length, 'attachment')}`, 'ok');
    if (failed.length) showToast(`Not uploaded: ${nameFailed(failed)}`, 'error');
    await refresh('/api/agendas');
  };

  const removeFile = async (submission: Submission, doc: SubmissionDoc, restore: () => void) => {
    try {
      await api(`/api/agendas/council/submissions/${submission.id}/documents/${doc.id}`, { method: 'DELETE' });
      showToast(`Removed "${doc.filename}"`, 'ok');
      await refresh('/api/agendas');
      restore();
    } catch (err) {
      // What a failed request or upload throws is an Error.
      showToast((err as Error).message, 'error');
    }
  };

  const startEdit = (s: Submission) => {
    openForm(s);
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  };

  // Once it is decided, a proposal can no longer be edited.
  useEditAddress('proposal', {
    rows: undecided, editingId, open: startEdit, close: () => openForm(null),
  });

  const deleteSubmission = async (s: Submission, restore: () => void) => {
    try {
      await api(`/api/agendas/council/submissions/${s.id}`, { method: 'DELETE' });
      if (editingId === s.id) openForm(null);
      showToast('Submission deleted', 'ok');
      await refresh('/api/agendas');
      announce(`Deleted ${s.title}`);
      restore();
    } catch (err) {
      showToast((err as Error).message, 'error');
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
              Published Agendas &rarr;
            </button>
          )}
          <button type="button" className="btn sm" onClick={() => setGuideOpen(true)}>
            Clerk &amp; Council Quick Guide
          </button>
        </div>
      </div>
      {guideOpen && <AgendaQuickGuideModal onClose={() => setGuideOpen(false)} />}

      <div className="card">
        <h2 ref={formHeadingRef} tabIndex={-1}>{editingId !== null ? 'Edit Proposed Agenda Item' : 'Submit an Agenda Item'}</h2>
        <p className="muted flush-top">
          Give it a title and say why it matters. The clerk reviews it and puts it on an agenda.
        </p>
        <ProposalForm proposal={proposal} onProposal={setProposal} openForm={openForm} targets={listOf(targets.data)} sendFiles={sendFiles} showToast={showToast} />
      </div>

      <MySubmissions
        submissions={submissions}
        loaded={loaded}
        loadError={loadError}
        onRetry={reload}
        uploadSubmissionFiles={uploadSubmissionFiles}
        showToast={showToast}
        removeFile={removeFile}
        onEdit={startEdit}
        onDelete={deleteSubmission}
      />
    </section>
  );
}
