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

import { api } from '../../../core/api.js';
import { openedParts } from '../../../core/openedText.js';
import { changedRecordFields } from '../../../core/recordForm.js';
import { prerequisiteOf } from './application.js';
import type { Application, Draft, QueuedDoc } from './application.js';
import type { CustomData, PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

function buildPayload(answers: Application) {
  const byContractor = answers.performed_by === 'contractor';
  return {
    permit_type_id: Number(answers.permit_type_id),
    permit_use_id: Number(answers.permit_use_id),
    applicant_name: answers.applicant_name.trim(),
    applicant_email: answers.applicant_email.trim(),
    applicant_phone: answers.applicant_phone.trim(),
    property_address: answers.property_address.trim(),
    building_name: answers.building_name.trim(),
    suite_name: answers.suite_name.trim(),
    parcel_id: answers.parcel_id.trim(),
    owner_name: answers.owner_name.trim(),
    contractor_id: byContractor && answers.contractor_id ? Number(answers.contractor_id) : null,
    contractor_name: byContractor ? answers.contractor_name.trim() : '',
    contractor_license: byContractor ? answers.contractor_license.trim() : '',
    performed_by: answers.performed_by,
    project_description: answers.project_description.trim(),
    estimated_value: answers.estimated_value.trim(),
    project_name: answers.project_name.trim(),
    custom_data: answers.custom_data,
    accepted_terms: answers.accepted_terms,
  };
}

async function updateDraft(answers: Application, { permit }: Draft) {
  const { custom_data: typed, ...details } = buildPayload(answers);
  const custom_data = changedRecordFields(typed, permit.custom_data);
  const body = { ...details, custom_data };
  const chosen = answers.prerequisite_permit_id;
  return api<PermitDetailOut>(`/api/permits/${permit.id}/draft`, {
    method: 'PATCH',
    body: JSON.stringify(chosen === String(prerequisiteOf(permit)?.permit_id ?? '')
      ? body
      : { ...body, prerequisite_permit_id: chosen ? Number(chosen) : null }),
    opened: {
      ...Object.fromEntries(Object.keys(details).map((name) => [name, permit[name as keyof typeof details]])),
      ...openedParts('custom_data', custom_data, permit.custom_data),
    },
  });
}

const createPermit = (answers: Application, asDraft: boolean) => api<PermitDetailOut>('/api/permits', {
  method: 'POST',
  body: JSON.stringify({
    ...buildPayload(answers),
    prerequisite_permit_id: answers.prerequisite_permit_id ? Number(answers.prerequisite_permit_id) : null,
    save_as_draft: asDraft,
  }),
});

async function uploadDocument({ file, category, item }: QueuedDoc, saved: PermitDetail, correcting: boolean) {
  const fd = new FormData();
  fd.append('file', file);
  fd.append('doc_category', category);
  if (item) fd.append('checklist_item', item);
  try {
    await api(`/api/permits/${saved.id}/documents`, { method: 'POST', body: fd });
  } catch (error) {
    throw new Error(`"${file.name}" could not be uploaded: ${(error as Error).message} Your ${correcting ? 'changes to' : 'application is saved as draft'} ${saved.permit_number}${correcting ? ' are saved' : ''}. Remove the file or try again.`, { cause: error });
  }
}

function savedMessage(permit: PermitDetail, asDraft: boolean, correcting: boolean) {
  if (!asDraft) return `Permit ${permit.permit_number} ${correcting ? 'sent back to the city' : 'submitted'}`;
  return correcting ? `Changes to ${permit.permit_number} saved; send it back when you are done` : `Draft ${permit.permit_number} saved`;
}

/** How far a save came. When a later step fails, the next try goes on from here. */
export interface Progress {
  draft: Draft | null;
  submitted: PermitDetail | null;
  uploaded: File[];
  /** The answers as saved, those of somebody else included. */
  answers: CustomData | null;
}

/** Saves the record, uploads what was chosen, then submits unless it is only being saved. Notes each step in `progress`. */
export async function saveApplication(answers: Application, asDraft: boolean, progress: Progress) {
  const correcting = Boolean(progress.draft?.correcting);
  let saved = progress.submitted;
  if (!saved && progress.draft) {
    saved = await updateDraft(answers, progress.draft);
    progress.answers = saved.custom_data || {};
    progress.draft = { ...progress.draft, permit: saved };
  } else if (!saved) {
    // With documents to attach, start as a draft: if an upload fails the application
    // is not submitted without it, and trying again continues the same record.
    const startAsDraft = asDraft || answers.files.length > 0;
    saved = await createPermit(answers, startAsDraft);
    if (startAsDraft) progress.draft = { permit: saved, correcting: false, documents: [] };
    else progress.submitted = saved;
  }
  for (const doc of answers.files) {
    await uploadDocument(doc, saved, correcting);
    progress.uploaded.push(doc.file);
    const { file, ...kind } = doc;
    if (progress.draft) progress.draft = { ...progress.draft, documents: [...progress.draft.documents, { ...kind, name: file.name }] };
  }
  if (!asDraft && !progress.submitted) {
    saved = await api<PermitDetailOut>(`/api/permits/${saved.id}/${correcting ? 'resubmit' : 'submit'}`, { method: 'POST' });
    progress.submitted = saved;
  }
  return { saved, message: savedMessage(saved, asDraft, correcting) };
}
