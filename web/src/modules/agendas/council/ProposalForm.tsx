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

import React from 'react';
import type { Dispatch, SetStateAction } from 'react';
import { useWatch } from 'react-hook-form';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { refresh } from '../../../core/loaded.js';
import { nameFailed } from '../../../core/sendEach.js';
import type { FailedFile } from '../../../core/sendEach.js';
import type { ShowToast } from '../../../core/toast.jsx';
import type { CouncilSubmissionOut } from '../../../core/apiTypes/index.js';
import type { EditedSubmission, TargetAgenda } from '../types.js';
import ProposalAttachments from './ProposalAttachments.jsx';
import ProposalFields from './ProposalFields.jsx';
import { BLANK_PROPOSAL, fieldsToPayload, toFields, toPayload } from './proposalFields.js';
import type { ProposalValues } from './ProposalFields.jsx';

/** What is in the form. */
export interface OpenProposal {
  /** Another number starts the form afresh. */
  turn: number;
  /** The saved proposal, if it is not a new one. */
  editing: EditedSubmission | null;
  /** Files of it that were refused, to try again. */
  files: File[];
  /** What was done last. */
  message: string;
}

interface ProposalFormProps {
  proposal: OpenProposal;
  onProposal: Dispatch<SetStateAction<OpenProposal>>;
  /** Starts afresh with a saved proposal, or a blank one. */
  openForm: (editing: EditedSubmission | null, message?: string) => void;
  targets: TargetAgenda[];
  sendFiles: (submissionId: number, files: File[]) => Promise<FailedFile[]>;
  showToast: ShowToast;
}

export default function ProposalForm({ proposal, onProposal, openForm, targets, sendFiles, showToast }: ProposalFormProps) {
  const { turn, editing, files: refused, message } = proposal;
  const values: ProposalValues = { ...(editing ? toFields(editing) : BLANK_PROPOSAL), files: refused };
  const form = useAppForm({
    values,
    record: turn,
    send: async ({ files, ...fields }) => {
      onProposal((now) => ({ ...now, message: '' }));
      const payload = fieldsToPayload(fields);
      const current = editing ?? await api<CouncilSubmissionOut>('/api/agendas/council/submissions', { method: 'POST', body: JSON.stringify(payload) });
      if (editing) {
        const saved = toPayload(editing);
        // The names below come from a payload of the same shape.
        const changed = Object.fromEntries(Object.entries(payload).filter(([name, value]) => value !== saved[name as keyof typeof saved]));
        if (Object.keys(changed).length) {
          await api<CouncilSubmissionOut>(`/api/agendas/council/submissions/${editing.id}`, { method: 'PATCH', body: JSON.stringify(changed), opened: saved });
        }
      }
      return { saved: { ...current, ...payload }, failed: await sendFiles(current.id, files) };
    },
    done: ({ saved, failed }) => {
      void refresh('/api/agendas');
      if (failed.length) {
        // The item itself is saved: keep it open so trying again only sends the missing files.
        onProposal((now) => ({ ...now, editing: saved, files: failed.map((f) => f.file) }));
        throw new Error(`The item was saved, but these attachments were not uploaded: ${nameFailed(failed)}. Remove them or save again to retry.`);
      }
      openForm(null, editing ? 'Proposed agenda item updated.' : 'Agenda item submitted for staff review.');
      showToast(editing ? 'Submission updated' : 'Submitted to staff', 'ok');
    },
  });
  const files = useWatch({ control: form.control, name: 'files' });

  return (
    <Form of={form} id="council-submit-form">
      <ProposalFields form={form} editing={editing} targets={targets} hasError={Boolean(form.error) && !refused.length}>
        <ProposalAttachments files={files} onChange={(next) => form.set('files', next)} />
      </ProposalFields>
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{editing ? 'Save Changes' : 'Submit Item'}</BusyButton>
        {editing && <button type="button" className="btn" onClick={() => openForm(null)}>Cancel Edit</button>}
      </div>
      {message && <div className="ok-msg">{message}</div>}
    </Form>
  );
}
