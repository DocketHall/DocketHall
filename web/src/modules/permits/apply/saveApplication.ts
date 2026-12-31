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
import type { PermitDetail } from '../detailTypes.js';
import type { ApplicationForm } from './useApplicationFields.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

export function buildPayload(form: ApplicationForm) {
  const {
    typeId, useId, applicantName, applicantEmail, applicantPhone, propertyAddress, buildingName, suiteName,
    parcelId, ownerName, performedBy, contractorId, contractorName, contractorLicense, projectDesc, estValue,
    projectName, customData, acceptedTerms,
  } = form;
  return {
    permit_type_id: Number(typeId),
    permit_use_id: Number(useId),
    applicant_name: applicantName.trim(),
    applicant_email: applicantEmail.trim(),
    applicant_phone: applicantPhone.trim(),
    property_address: propertyAddress.trim(),
    building_name: buildingName.trim(),
    suite_name: suiteName.trim(),
    parcel_id: parcelId.trim(),
    owner_name: ownerName.trim(),
    contractor_id: performedBy === 'contractor' && contractorId ? Number(contractorId) : null,
    contractor_name: performedBy === 'contractor' ? contractorName.trim() : '',
    contractor_license: performedBy === 'contractor' ? contractorLicense.trim() : '',
    project_description: projectDesc.trim(),
    estimated_value: estValue.trim(),
    project_name: projectName.trim(),
    custom_data: customData,
    accepted_terms: acceptedTerms,
  };
}

type Payload = ReturnType<typeof buildPayload>;

const prerequisiteOf = (permit: PermitDetail) => (permit.linked_permits || []).find((l) => l.direction === 'prerequisite') || null;

async function updateDraft(form: ApplicationForm, payload: Payload) {
  const { draftId, prerequisitePermitId, savedPrerequisite, setSavedPrerequisite, openedPermit, setOpenedPermit, setCustomData } = form;
  const { custom_data: answers, ...details } = payload;
  const custom_data = changedRecordFields(answers, openedPermit?.custom_data);
  const body = { ...details, custom_data };
  const saved = await api<PermitDetailOut>(`/api/permits/${draftId}/draft`, {
    method: 'PATCH',
    body: JSON.stringify(prerequisitePermitId === String(savedPrerequisite?.permit_id ?? '')
      ? body
      : { ...body, prerequisite_permit_id: prerequisitePermitId ? Number(prerequisitePermitId) : null }),
    opened: openedPermit && {
      ...Object.fromEntries(Object.keys(details).map((name) => [name, openedPermit[name as keyof typeof details]])),
      ...openedParts('custom_data', custom_data, openedPermit.custom_data),
    },
  });
  // The answers of somebody else come into the form, and what was typed while this ran stays.
  setCustomData((now) => ({ ...saved.custom_data, ...changedRecordFields(now, answers) }));
  setOpenedPermit(saved);
  setSavedPrerequisite(prerequisiteOf(saved));
  return saved;
}

async function createPermit(form: ApplicationForm, payload: Payload, asDraft: boolean) {
  const { queuedDocs, prerequisitePermitId, setDraftId, setDraftNumber, setSavedPrerequisite, setSubmittedPermit, setOpenedPermit } = form;
  // With documents to attach, start as a draft: if an upload fails the application
  // is not submitted without it, and trying again continues the same record.
  const startAsDraft = asDraft || queuedDocs.length > 0;
  const saved = await api<PermitDetailOut>('/api/permits', {
    method: 'POST',
    body: JSON.stringify({
      ...payload,
      prerequisite_permit_id: prerequisitePermitId ? Number(prerequisitePermitId) : null,
      save_as_draft: startAsDraft,
    }),
  });
  if (startAsDraft) {
    setDraftId(saved.id);
    setOpenedPermit(saved);
    setDraftNumber(saved.permit_number || '');
    setSavedPrerequisite(prerequisiteOf(saved));
  } else {
    setSubmittedPermit(saved);
  }
  return saved;
}

async function uploadDocuments(form: ApplicationForm, saved: PermitDetail) {
  const { queuedDocs, correcting, setQueuedDocs, setDraftDocs } = form;
  for (const item of queuedDocs) {
    const fd = new FormData();
    fd.append('file', item.file);
    fd.append('doc_category', item.category);
    if (item.item) fd.append('checklist_item', item.item);
    try {
      await api(`/api/permits/${saved.id}/documents`, { method: 'POST', body: fd });
    } catch (error) {
      throw new Error(`"${item.file.name}" could not be uploaded: ${(error as Error).message} Your ${correcting ? 'changes to' : 'application is saved as draft'} ${saved.permit_number}${correcting ? ' are saved' : ''}. Remove the file or try again.`, { cause: error });
    }
    setQueuedDocs((prev) => prev.filter((q) => q !== item));
    setDraftDocs((prev) => [...prev, { category: item.category, name: item.file.name, ...(item.item ? { item: item.item } : {}) }]);
  }
}

function savedMessage(permit: PermitDetail, asDraft: boolean, correcting: boolean) {
  if (!asDraft) return `Permit ${permit.permit_number} ${correcting ? 'sent back to the city' : 'submitted'}`;
  return correcting ? `Changes to ${permit.permit_number} saved; send it back when you are done` : `Draft ${permit.permit_number} saved`;
}

/** Saves the record, uploads what is queued, then submits unless it is only being saved. */
export async function saveApplication(form: ApplicationForm, asDraft: boolean) {
  const { submittedPermit, draftId, queuedDocs, correcting, setSubmittedPermit } = form;
  const payload = buildPayload(form);
  let saved;
  if (submittedPermit) {
    saved = submittedPermit;
  } else if (draftId) {
    saved = await updateDraft(form, payload);
  } else {
    saved = await createPermit(form, payload, asDraft);
  }
  await uploadDocuments(form, saved);
  if (!asDraft && (draftId || queuedDocs.length > 0)) {
    saved = await api<PermitDetail>(`/api/permits/${saved.id}/${correcting ? 'resubmit' : 'submit'}`, { method: 'POST' });
    setSubmittedPermit(saved);
  }
  return { saved, message: savedMessage(saved, asDraft, correcting) };
}
