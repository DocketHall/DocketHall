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

import { useState } from 'react';
import type { ContractorCheck, CustomData, LinkedPermit, PermitDetail, RegisteredContractor } from '../detailTypes.js';

export interface Contact { name: string; email: string; phone: string }
export interface QueuedDoc { file: File; category: string; item?: string }
export interface DraftDoc { category: string; name: string; item?: string }
/** A permit this application can depend on. */
export type LinkCandidate = Pick<PermitDetail, 'id' | 'permit_number' | 'permit_type_name' | 'permit_use_name' | 'property_address' | 'status' | 'project_name'>;
export type SavedPrerequisite = LinkedPermit & { id?: number };
export type ApplicationForm = ReturnType<typeof useApplicationFields>['form'];
export type ApplicationSetters = ReturnType<typeof useApplicationFields>['setters'];

/** Who is applying, for what, and where. */
function useMainFields(initialContact: Contact) {
  const [typeId, setTypeId] = useState('');
  const [useId, setUseId] = useState('');
  const [applicantName, setApplicantName] = useState(initialContact.name);
  const [applicantEmail, setApplicantEmail] = useState(initialContact.email);
  const [applicantPhone, setApplicantPhone] = useState(initialContact.phone);
  const [propertyAddress, setPropertyAddress] = useState('');
  const [buildingName, setBuildingName] = useState('');
  const [suiteName, setSuiteName] = useState('');
  const [parcelId, setParcelId] = useState('');
  const [ownerName, setOwnerName] = useState('');
  const [projectDesc, setProjectDesc] = useState('');
  const [estValue, setEstValue] = useState('');
  const [projectName, setProjectName] = useState('');
  const [customData, setCustomData] = useState<CustomData>({});
  const [prerequisitePermitId, setPrerequisitePermitId] = useState('');
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [parcelSearch, setParcelSearch] = useState('');
  const [projectGoal, setProjectGoal] = useState('');
  const [goalHint, setGoalHint] = useState('');
  const [foundDesc, setFoundDesc] = useState(''); // the description the permit finder filled in
  const [activeBucket, setActiveBucket] = useState('');
  // useState setters never change, so this one object is safe to depend on.
  const [setters] = useState(() => ({
    setTypeId, setUseId, setApplicantName, setApplicantEmail, setApplicantPhone, setPropertyAddress,
    setBuildingName, setSuiteName, setParcelId, setOwnerName, setProjectDesc, setEstValue, setProjectName,
    setCustomData, setPrerequisitePermitId, setAcceptedTerms, setParcelSearch, setProjectGoal, setGoalHint,
    setActiveBucket, setFoundDesc,
  }));
  return {
    values: {
      typeId, useId, applicantName, applicantEmail, applicantPhone, propertyAddress, buildingName, suiteName,
      parcelId, ownerName, projectDesc, estValue, projectName, customData, prerequisitePermitId, acceptedTerms,
      parcelSearch, projectGoal, goalHint, activeBucket, foundDesc,
    },
    setters,
  };
}

function useContractorFields() {
  const [performedBy, setPerformedBy] = useState('contractor');
  const [contractorId, setContractorId] = useState('');
  const [contractorName, setContractorName] = useState('');
  const [contractorLicense, setContractorLicense] = useState('');
  const [contractorCheck, setContractorCheck] = useState<ContractorCheck | null>(null);
  const [manualContractor, setManualContractor] = useState(false);
  const [registeredContractors, setRegisteredContractors] = useState<RegisteredContractor[]>([]);
  const [setters] = useState(() => ({
    setPerformedBy, setContractorId, setContractorName, setContractorLicense, setContractorCheck,
    setManualContractor, setRegisteredContractors,
  }));
  return {
    values: {
      performedBy, contractorId, contractorName, contractorLicense, contractorCheck, manualContractor,
      registeredContractors,
    },
    setters,
  };
}

/** The saved record behind the form: draft, correction or submitted permit, and its documents. */
function useRecordState() {
  const [savedPrerequisite, setSavedPrerequisite] = useState<SavedPrerequisite | null>(null); // the one already saved with the draft
  const [linkCandidates, setLinkCandidates] = useState<LinkCandidate[]>([]);
  const [queuedDocs, setQueuedDocs] = useState<QueuedDoc[]>([]); // { file, category }
  const [draftDocs, setDraftDocs] = useState<DraftDoc[]>([]); // { category, name } of files already uploaded to the draft
  const [submitting, setSubmitting] = useState(false);
  const [draftId, setDraftId] = useState<number | null>(null);
  const [openedPermit, setOpenedPermit] = useState<PermitDetail | null>(null); // the draft as this page last read it
  const [draftNumber, setDraftNumber] = useState('');
  const [correcting, setCorrecting] = useState(false); // the city asked for changes to this application
  const [correctingName, setCorrectingName] = useState('');
  const [correctingNote, setCorrectingNote] = useState(''); // what the city asked for
  const [submittedPermit, setSubmittedPermit] = useState<PermitDetail | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [checking, setChecking] = useState(false); // the answers are shown before they are sent
  const [setters] = useState(() => ({
    setSavedPrerequisite, setLinkCandidates, setQueuedDocs, setDraftDocs, setSubmitting, setDraftId, setOpenedPermit,
    setDraftNumber, setCorrecting, setCorrectingName, setCorrectingNote, setSubmittedPermit, setErr, setChecking,
  }));
  return {
    values: {
      savedPrerequisite, linkCandidates, queuedDocs, draftDocs, submitting, draftId, openedPermit, draftNumber, correcting,
      correctingName, correctingNote, submittedPermit, err, checking,
    },
    setters,
  };
}

/**
 * All of the page's state. It lives on the page because sections of the form come and go.
 * `form` is this render's values and setters; `setters` is the same object on every render.
 */
export function useApplicationFields(initialContact: Contact) {
  const main = useMainFields(initialContact);
  const contractor = useContractorFields();
  const record = useRecordState();
  const [setters] = useState(() => ({ ...main.setters, ...contractor.setters, ...record.setters }));
  return { form: { ...main.values, ...contractor.values, ...record.values, ...setters }, setters };
}
