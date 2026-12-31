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

import { PERMIT_PREFILL_STORAGE_KEY } from '../../../core/api.js';
import type { Catalog, Contractor, PermitDetail } from '../detailTypes.js';
import type { ApplicationSetters } from './useApplicationFields.js';

const text = (value: string | null | undefined) => value || '';
const idText = (value: number | null | undefined) => (value ? String(value) : '');

type InitialId = number | null | undefined;

export function preselect(data: Catalog, initialTypeId: InitialId, initialUseId: InitialId, set: ApplicationSetters) {
  const { setTypeId, setUseId } = set;
  const types = data.types || [];
  const uses = data.uses || [];
  const chosenType = initialTypeId && types.find(t => t.id === initialTypeId);
  if (chosenType) {
    setTypeId(String(chosenType.id));
    const typeUses = uses.filter(u => u.permit_type_id === chosenType.id);
    const chosenUse = (initialUseId && typeUses.find(u => u.id === initialUseId)) || (typeUses.length === 1 && typeUses[0]);
    if (chosenUse) setUseId(String(chosenUse.id));
  }
}

/** What the applicant's own registration says. Only blanks are filled in. */
export function fillFromContractor(c: Partial<Contractor>, set: ApplicationSetters) {
  const { setApplicantName, setApplicantEmail, setApplicantPhone, setContractorId, setContractorName, setContractorLicense } = set;
  const knownName = (c.contact_name || c.business_name || '').trim();
  if (knownName) setApplicantName(prev => prev || knownName);
  const { email, phone } = c;
  if (email) setApplicantEmail(prev => prev || email.trim());
  if (phone) setApplicantPhone(prev => prev || phone.trim());
  if (c.id) {
    setContractorId(prev => prev || String(c.id));
    setContractorName(prev => prev || c.business_name || '');
    setContractorLicense(prev => prev || c.license_number || '');
  }
}

/** The contact of the applicant's latest application. Only blanks are filled in. */
export function fillFromPermit(latest: PermitDetail, { setApplicantName, setApplicantEmail, setApplicantPhone }: ApplicationSetters) {
  const { applicant_name: name, applicant_email: email, applicant_phone: phone } = latest;
  if (name) setApplicantName(prev => prev || name.trim());
  if (email) setApplicantEmail(prev => prev || email.trim());
  if (phone) setApplicantPhone(prev => prev || phone.trim());
}

function restoreContractor(d: PermitDetail, set: ApplicationSetters) {
  if (d.contractor_id || d.contractor_name || d.contractor_license) {
    set.setPerformedBy('contractor');
    set.setContractorId(idText(d.contractor_id));
    set.setContractorName(text(d.contractor_name));
    set.setContractorLicense(text(d.contractor_license));
    set.setManualContractor(!d.contractor_id);
  } else {
    set.setPerformedBy('owner');
  }
}

function restoreProperty(d: PermitDetail, set: ApplicationSetters) {
  set.setPropertyAddress(text(d.property_address));
  set.setBuildingName(text(d.building_name));
  set.setSuiteName(text(d.suite_name));
  set.setParcelId(text(d.parcel_id));
  set.setOwnerName(text(d.owner_name));
}

function restoreProject(d: PermitDetail, set: ApplicationSetters) {
  set.setProjectDesc(text(d.project_description));
  set.setEstValue(text(d.estimated_value));
  set.setProjectName(text(d.project_name));
  set.setCustomData(d.custom_data || {});
  set.setAcceptedTerms(Boolean(d.accepted_terms));
}

function restoreLinks(d: PermitDetail, set: ApplicationSetters) {
  const prerequisite = (d.linked_permits || []).find((l) => l.direction === 'prerequisite');
  if (prerequisite) {
    set.setSavedPrerequisite(prerequisite);
    set.setPrerequisitePermitId(String(prerequisite.permit_id));
  }
  set.setDraftDocs((d.documents || []).filter((doc) => !doc.is_superseded).map((doc) => ({ category: text(doc.doc_category), name: text(doc.filename), ...(doc.checklist_item ? { item: doc.checklist_item } : {}) })));
}

export function restoreDraft(d: PermitDetail, set: ApplicationSetters) {
  set.setCorrecting(d.status === 'needs_info');
  set.setCorrectingName(`${d.permit_type_name}: ${d.permit_use_name}`);
  set.setCorrectingNote(text(d.review_notes));
  set.setDraftId(d.id);
  set.setOpenedPermit(d);
  set.setDraftNumber(text(d.permit_number));
  if (d.permit_type_id) set.setTypeId(String(d.permit_type_id));
  if (d.permit_use_id) set.setUseId(String(d.permit_use_id));
  set.setApplicantName(text(d.applicant_name));
  set.setApplicantEmail(text(d.applicant_email));
  set.setApplicantPhone(text(d.applicant_phone));
  restoreProperty(d, set);
  restoreContractor(d, set);
  restoreProject(d, set);
  restoreLinks(d, set);
}

/** Details another page hands over. */
type Prefill = Partial<Record<PrefillField, string>> & { prerequisite_permit_id?: number };
type PrefillField = 'project_name' | 'property_address' | 'parcel_id' | 'owner_name' | 'applicant_name' | 'applicant_email' | 'applicant_phone';

function applyPrefill(pf: Prefill, set: ApplicationSetters) {
  const fields: [PrefillField, (value: string) => void][] = [
    ['project_name', set.setProjectName],
    ['property_address', set.setPropertyAddress],
    ['parcel_id', set.setParcelId],
    ['owner_name', set.setOwnerName],
    ['applicant_name', set.setApplicantName],
    ['applicant_email', set.setApplicantEmail],
    ['applicant_phone', set.setApplicantPhone],
  ];
  for (const [key, setValue] of fields) {
    const value = pf[key];
    if (value) setValue(value);
  }
  if (pf.prerequisite_permit_id) set.setPrerequisitePermitId(String(pf.prerequisite_permit_id));
}

/** Fill in the details carried over from another page in session storage. Returns the draft to resume, if one is. */
export function takeHandoff(set: ApplicationSetters): number | null {
  let draftId = null;
  try {
    const draftRaw = sessionStorage.getItem('dockethall_permit_draft_id');
    if (draftRaw) {
      sessionStorage.removeItem('dockethall_permit_draft_id');
      draftId = Number(draftRaw);
    }
    const raw = sessionStorage.getItem(PERMIT_PREFILL_STORAGE_KEY);
    if (raw) {
      sessionStorage.removeItem(PERMIT_PREFILL_STORAGE_KEY);
      applyPrefill(JSON.parse(raw), set);
    }
  } catch {} // private browsing or a damaged handoff: the form starts blank
  return draftId;
}
