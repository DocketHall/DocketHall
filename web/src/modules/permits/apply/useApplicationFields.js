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

/** Who is applying, for what, and where. */
function useMainFields(initialContact) {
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
  const [customData, setCustomData] = useState({});
  const [prerequisitePermitId, setPrerequisitePermitId] = useState('');
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [parcelSearch, setParcelSearch] = useState('');
  const [projectGoal, setProjectGoal] = useState('');
  const [goalHint, setGoalHint] = useState('');
  const [activeBucket, setActiveBucket] = useState('');
  // useState setters never change, so this one object is safe to depend on.
  const [setters] = useState(() => ({
    setTypeId, setUseId, setApplicantName, setApplicantEmail, setApplicantPhone, setPropertyAddress,
    setBuildingName, setSuiteName, setParcelId, setOwnerName, setProjectDesc, setEstValue, setProjectName,
    setCustomData, setPrerequisitePermitId, setAcceptedTerms, setParcelSearch, setProjectGoal, setGoalHint,
    setActiveBucket,
  }));
  return {
    values: {
      typeId, useId, applicantName, applicantEmail, applicantPhone, propertyAddress, buildingName, suiteName,
      parcelId, ownerName, projectDesc, estValue, projectName, customData, prerequisitePermitId, acceptedTerms,
      parcelSearch, projectGoal, goalHint, activeBucket,
    },
    setters,
  };
}

function useContractorFields() {
  const [performedBy, setPerformedBy] = useState('contractor');
  const [contractorId, setContractorId] = useState('');
  const [contractorName, setContractorName] = useState('');
  const [contractorLicense, setContractorLicense] = useState('');
  const [contractorCheck, setContractorCheck] = useState(null);
  const [manualContractor, setManualContractor] = useState(false);
  const [registeredContractors, setRegisteredContractors] = useState([]);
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
  const [savedPrerequisite, setSavedPrerequisite] = useState(null); // the one already saved with the draft
  const [linkCandidates, setLinkCandidates] = useState([]);
  const [queuedDocs, setQueuedDocs] = useState([]); // { file, category }
  const [draftDocs, setDraftDocs] = useState([]); // { category, name } of files already uploaded to the draft
  const [submitting, setSubmitting] = useState(false);
  const [draftId, setDraftId] = useState(null);
  const [draftNumber, setDraftNumber] = useState('');
  const [correcting, setCorrecting] = useState(false); // the city asked for changes to this application
  const [correctingName, setCorrectingName] = useState('');
  const [submittedPermit, setSubmittedPermit] = useState(null);
  const [err, setErr] = useState(null);
  const [checking, setChecking] = useState(false); // the answers are shown before they are sent
  const [setters] = useState(() => ({
    setSavedPrerequisite, setLinkCandidates, setQueuedDocs, setDraftDocs, setSubmitting, setDraftId,
    setDraftNumber, setCorrecting, setCorrectingName, setSubmittedPermit, setErr, setChecking,
  }));
  return {
    values: {
      savedPrerequisite, linkCandidates, queuedDocs, draftDocs, submitting, draftId, draftNumber, correcting,
      correctingName, submittedPermit, err, checking,
    },
    setters,
  };
}

/**
 * All of the page's state. It lives on the page because sections of the form come and go.
 * `form` is this render's values and setters; `setters` is the same object on every render.
 */
export function useApplicationFields(initialContact) {
  const main = useMainFields(initialContact);
  const contractor = useContractorFields();
  const record = useRecordState();
  const [setters] = useState(() => ({ ...main.setters, ...contractor.setters, ...record.setters }));
  return { form: { ...main.values, ...contractor.values, ...record.values, ...setters }, setters };
}
