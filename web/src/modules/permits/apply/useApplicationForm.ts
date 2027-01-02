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

import { useRef, useState } from 'react';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { saveKnownContact } from '../../../core/contactPrefill.js';
import { errorFields } from '../../../core/FormError.jsx';
import { useAppForm } from '../../../core/form.js';
import { changedRecordFields } from '../../../core/recordForm.js';
import { useToast } from '../../../core/toast.jsx';
import { saveApplication } from './saveApplication.js';
import { unfinished } from './useAnswerCheck.js';
import type { Progress } from './saveApplication.js';
import type { Application, Draft } from './application.js';
import type { SetStart } from './useLoadApplication.js';
import type { PermitDetail } from '../detailTypes.js';

function confirmWithout(missing: string[]) {
  return confirmAction({
    title: 'Submit without all documents?',
    message: `This application is missing: ${missing.join(', ')}. The city cannot finish its review without ${missing.length === 1 ? 'it' : 'them'}. You can submit now and add documents later.`,
    confirmLabel: 'Submit Without Documents',
  });
}

/** The application being filled in, which is saved as a draft or submitted. */
export function useApplicationForm({ start, setStart, draft, setDraft, forSomeoneElse, fromQueue, setChecking, onNavigate, complete }: {
  start: { record: number | null; values: Application }; setStart: SetStart; draft: Draft | null; setDraft: (draft: Draft | null) => void;
  forSomeoneElse: boolean; fromQueue?: boolean; setChecking: (checking: boolean) => void; onNavigate: (hash: string) => void;
  /** The answers with what is known of the applicant, as the page shows them. */
  complete: (values: Application) => Application;
}) {
  const showToast = useToast();
  const [submitted, setSubmitted] = useState<PermitDetail | null>(null);
  const asDraft = useRef(false);

  /** Take what was sent off the form, and put in what somebody else answered. What was typed since stays. */
  const catchUp = (sent: Application, { uploaded, answers }: Progress) => {
    const now = form.getValues();
    if (uploaded.length) form.set('files', now.files.filter((doc) => !uploaded.includes(doc.file)));
    if (answers) form.set('custom_data', { ...answers, ...changedRecordFields(now.custom_data, sent.custom_data) });
  };

  const form = useAppForm({
    ...start,
    send: async (values) => {
      const progress: Progress = { draft, submitted, uploaded: [], answers: null };
      if (!forSomeoneElse) saveKnownContact({ name: values.applicant_name, email: values.applicant_email, phone: values.applicant_phone });
      try {
        return { ...await saveApplication(complete(values), asDraft.current, progress), progress };
      } catch (error) {
        catchUp(values, progress);
        // A field to correct is on the form; anything else can be tried again from here.
        if (errorFields(error).length) setChecking(false);
        throw error;
      } finally {
        setDraft(progress.draft);
        setSubmitted(progress.submitted);
      }
    },
    done: ({ saved, message, progress }, sent) => {
      if (Object.keys(changedRecordFields(form.getValues(), sent)).length) catchUp(sent, progress);
      setStart((now) => ({ ...now, values: { ...sent, files: [], custom_data: progress.answers ?? sent.custom_data } }));
      // A draft is not in the queue until it is submitted.
      showToast(asDraft.current && fromQueue ? `${message}. To finish it, open My Permits in the Resident / Member menu` : message, 'ok');
      if (asDraft.current) onNavigate(fromQueue ? '#permits-review' : '#my-permits');
      else onNavigate(forSomeoneElse ? `#permits-review/${saved.id}` : '#my-permits');
    },
  });

  /** `missing`: the documents that the applicant is asked about before it is submitted. */
  const save = async (draftOnly: boolean, missing: string[] = []) => {
    if (form.busy) return;
    const unchosen = unfinished(form.getValues());
    if (unchosen) {
      form.setError(unchosen);
      return;
    }
    if (!submitted && missing.length > 0 && !(await confirmWithout(missing))) return;
    asDraft.current = draftOnly;
    await form.submit();
  };
  return { form, save };
}
