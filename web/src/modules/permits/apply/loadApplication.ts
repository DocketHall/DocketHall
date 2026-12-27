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

import { api, PERMIT_PREFILL_STORAGE_KEY } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import type { Dispatch, SetStateAction } from 'react';
import type { Catalog, Contractor, PermitDetail, ShowToast } from '../detailTypes.js';
import type { ApplicationSetters, LinkCandidate } from './useApplicationFields.js';

const text = (value: string | null | undefined) => value || '';
const idText = (value: number | null | undefined) => (value ? String(value) : '');

type InitialId = number | null | undefined;

function preselect(data: Catalog, initialTypeId: InitialId, initialUseId: InitialId, set: ApplicationSetters) {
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

export function loadCatalog({ initialTypeId, initialUseId, setCatalog, set, showToast }: {
  initialTypeId: InitialId; initialUseId: InitialId; setCatalog: Dispatch<SetStateAction<Catalog>>;
  set: ApplicationSetters; showToast: ShowToast;
}) {
  api<Catalog>('/api/permits/catalog')
    .then((data) => {
      setCatalog(data);
      preselect(data, initialTypeId, initialUseId, set);
    })
    .catch(e => showToast(e.message, 'error'));
}

export function loadLinkCandidates({ setLinkCandidates, showToast }: Pick<ApplicationSetters, 'setLinkCandidates'> & { showToast: ShowToast }) {
  api<LinkCandidate[]>('/api/permits/link-candidates')
    .then((rows) => setLinkCandidates(Array.isArray(rows) ? rows : []))
    .catch((e) => showToast(`Your permits could not be loaded, so none can be linked: ${e.message}`, 'error'));
}

export function loadRegisteredContractors({ setRegisteredContractors, showToast }: Pick<ApplicationSetters, 'setRegisteredContractors'> & { showToast: ShowToast }) {
  fetchAllPages('/api/permits/contractors/registered', { firstPageBare: true })
    .then((rows) => setRegisteredContractors(Array.isArray(rows) ? rows : []))
    .catch((e) => showToast(`Registered contractors could not be loaded. Enter the contractor by hand: ${e.message}`, 'error'));
}

function fillFromContractor(c: Partial<Contractor>, set: ApplicationSetters) {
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

export function loadOwnContractor(set: ApplicationSetters) {
  api<{ contractor: Contractor | null }>('/api/permits/contractors/mine')
    .then((res) => {
      const c = res?.contractor;
      if (!c) return;
      fillFromContractor(c, set);
    })
    .catch(() => {}); // only fills in blanks, which can be typed instead
}

export function loadOwnContact({ setApplicantName, setApplicantEmail, setApplicantPhone }: ApplicationSetters) {
  api<PermitDetail[]>('/api/permits/mine')
    .then((rows) => {
      const latest = Array.isArray(rows) ? rows[0] : null;
      if (!latest) return;
      const { applicant_name: name, applicant_email: email, applicant_phone: phone } = latest;
      if (name) setApplicantName(prev => prev || name.trim());
      if (email) setApplicantEmail(prev => prev || email.trim());
      if (phone) setApplicantPhone(prev => prev || phone.trim());
    })
    .catch(() => {}); // only fills in blanks, which can be typed instead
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

function restoreDraft(d: PermitDetail, set: ApplicationSetters) {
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

/** A draft to resume, or details carried over from another page, handed over in session storage. */
export function loadHandoff({ set, showToast }: { set: ApplicationSetters; showToast: ShowToast }) {
  try {
    const draftRaw = sessionStorage.getItem('dockethall_permit_draft_id');
    if (draftRaw) {
      sessionStorage.removeItem('dockethall_permit_draft_id');
      api<PermitDetail>(`/api/permits/${Number(draftRaw)}`)
        .then((d) => {
          if (d && ['draft', 'needs_info'].includes(d.status)) restoreDraft(d, set);
        })
        .catch((e) => showToast(e.message, 'error'));
    }
    const raw = sessionStorage.getItem(PERMIT_PREFILL_STORAGE_KEY);
    if (raw) {
      sessionStorage.removeItem(PERMIT_PREFILL_STORAGE_KEY);
      applyPrefill(JSON.parse(raw), set);
    }
  } catch {} // private browsing or a damaged handoff: the form starts blank
}
