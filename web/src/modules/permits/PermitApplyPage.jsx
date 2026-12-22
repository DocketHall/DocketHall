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
import { useFeature } from '../../core/features.js';
import { api, formatSize, hasPermission, PERMIT_PREFILL_STORAGE_KEY, formatDateOnly } from '../../core/api.js';
import { formatStatusLabel } from '../../core/StatusBadge.jsx';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import CustomFieldsRenderer from './CustomFieldsRenderer.jsx';
import { applicationFeeText, upfrontFeeCents } from './permitFees.js';
import ParcelAutocompleteInput from './ParcelAutocompleteInput.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';

/** Documents an item asks for that are neither attached nor on file for the contractor. */
function missingDocuments(use, categories, contractorInsured) {
  const have = categories.join(' ').toLowerCase();
  return [
    use?.requires_plans && !have.includes('plan') && 'Design Plans',
    use?.requires_coi && !have.includes('insurance') && !contractorInsured && 'Certificate of Insurance',
    use?.requires_survey && !have.includes('survey') && 'Land Survey / Photos',
  ].filter(Boolean);
}

const PROJECT_CATEGORIES = [
  {
    id: 'build',
    title: 'Build or remodel on my property',
    examples: 'Decks, fences, sheds, roofing, additions, pools',
    match: /\b(build|zoning|shed|fence|deck|roof|remodel|addition|garage|porch|window|demolition|pool|solar|retaining|patio|driveway)\b/i,
  },
  {
    id: 'business',
    title: 'Run a business, animal, or special event',
    examples: 'Home occupation, chickens, dog license, canoe rack',
    match: /\b(home occupation|chicken|dog|pig|animal|canoe|kayak|small craft|recreation|business|event|conditional)\b/i,
  },
  {
    id: 'street',
    title: 'Work near the street, lake, or trees',
    examples: 'Excavation, sewer/water, lake stairs, shoreland grading',
    match: /\b(right of way|excavation|sewer|water|stairs|lifts|beach|land disturbance|landscaping|tree|grading|variance)\b/i,
  },
];

export default function PermitApplyPage({ initialTypeId = null, initialUseId = null, onNavigate, me = null }) {
  const keepRef = useKeepFocus();
  // Staff enter applications for other people, so nothing of their own is filled in.
  const forSomeoneElse = hasPermission(me, 'permits.manage');
  const initialContact = useMemo(
    () => (forSomeoneElse ? { name: '', email: '', phone: '' } : loadKnownContact(me)),
    [me, forSomeoneElse],
  );
  const [catalog, setCatalog] = useState({ settings: {}, types: [], uses: [] });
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
  const [performedBy, setPerformedBy] = useState('contractor');
  const [contractorId, setContractorId] = useState('');
  const [contractorName, setContractorName] = useState('');
  const [contractorLicense, setContractorLicense] = useState('');
  const [contractorCheck, setContractorCheck] = useState(null);
  const [manualContractor, setManualContractor] = useState(false);
  const [registeredContractors, setRegisteredContractors] = useState([]);
  const contractorsOn = useFeature('licensing', 'contractors');
  const [projectDesc, setProjectDesc] = useState('');
  const [estValue, setEstValue] = useState('');
  const [projectName, setProjectName] = useState('');
  const [customData, setCustomData] = useState({});
  const [prerequisitePermitId, setPrerequisitePermitId] = useState('');
  const [savedPrerequisite, setSavedPrerequisite] = useState(null); // the one already saved with the draft
  const [linkCandidates, setLinkCandidates] = useState([]);
  const [acceptedTerms, setAcceptedTerms] = useState(false);

  const [docCategory, setDocCategory] = useState('Certificate of Insurance');
  const [queuedDocs, setQueuedDocs] = useState([]); // { file, category }
  const [draftDocs, setDraftDocs] = useState([]); // categories already uploaded to the draft
  const [dropActive, setDropActive] = useState(false);
  const [parcelSearch, setParcelSearch] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [draftId, setDraftId] = useState(null);
  const [draftNumber, setDraftNumber] = useState('');
  const [correcting, setCorrecting] = useState(false); // the city asked for changes to this application
  const [correctingName, setCorrectingName] = useState('');
  const [submittedPermit, setSubmittedPermit] = useState(null);
  const [err, setErr] = useState('');
  const [projectGoal, setProjectGoal] = useState('');
  const [goalHint, setGoalHint] = useState('');
  const [activeBucket, setActiveBucket] = useState('');
  const fileRef = useRef(null);
  const contractorSeqRef = useRef(0);
  const showToast = useToast();

  useEffect(() => {
    api('/api/permits/catalog')
      .then((data) => {
        setCatalog(data);
        const types = data.types || [];
        const uses = data.uses || [];
        const chosenType = initialTypeId && types.find(t => t.id === initialTypeId);
        if (chosenType) {
          setTypeId(String(chosenType.id));
          const typeUses = uses.filter(u => u.permit_type_id === chosenType.id);
          const chosenUse = (initialUseId && typeUses.find(u => u.id === initialUseId)) || (typeUses.length === 1 && typeUses[0]);
          if (chosenUse) setUseId(String(chosenUse.id));
        }
      })
      .catch(e => showToast(e.message, 'error'));
    api('/api/permits/link-candidates')
      .then((rows) => setLinkCandidates(Array.isArray(rows) ? rows : []))
      .catch(() => {});
    if (contractorsOn) api('/api/permits/contractors/registered')
      .then((rows) => setRegisteredContractors(Array.isArray(rows) ? rows : []))
      .catch(() => {});
    if (contractorsOn && !forSomeoneElse) api('/api/permits/contractors/mine')
      .then((res) => {
        const c = res?.contractor;
        if (!c) return;
        const knownName = (c.contact_name || c.business_name || '').trim();
        if (knownName) setApplicantName(prev => prev || knownName);
        if (c.email) setApplicantEmail(prev => prev || c.email.trim());
        if (c.phone) setApplicantPhone(prev => prev || c.phone.trim());
        if (c.id) {
          setContractorId(prev => prev || String(c.id));
          setContractorName(prev => prev || c.business_name || '');
          setContractorLicense(prev => prev || c.license_number || '');
        }
      })
      .catch(() => {});
    if (!forSomeoneElse) api('/api/permits/mine')
      .then((rows) => {
        const latest = Array.isArray(rows) ? rows[0] : null;
        if (!latest) return;
        if (latest.applicant_name) setApplicantName(prev => prev || latest.applicant_name.trim());
        if (latest.applicant_email) setApplicantEmail(prev => prev || latest.applicant_email.trim());
        if (latest.applicant_phone) setApplicantPhone(prev => prev || latest.applicant_phone.trim());
      })
      .catch(() => {});
    try {
      const draftRaw = sessionStorage.getItem('dockethall_permit_draft_id');
      if (draftRaw) {
        sessionStorage.removeItem('dockethall_permit_draft_id');
        api(`/api/permits/${Number(draftRaw)}`)
          .then((d) => {
            if (d && ['draft', 'needs_info'].includes(d.status)) {
              setCorrecting(d.status === 'needs_info');
              setCorrectingName(`${d.permit_type_name}: ${d.permit_use_name}`);
              setDraftId(d.id);
              setDraftNumber(d.permit_number || '');
              if (d.permit_type_id) setTypeId(String(d.permit_type_id));
              if (d.permit_use_id) setUseId(String(d.permit_use_id));
              setApplicantName(d.applicant_name || '');
              setApplicantEmail(d.applicant_email || '');
              setApplicantPhone(d.applicant_phone || '');
              setPropertyAddress(d.property_address || '');
              setBuildingName(d.building_name || '');
              setSuiteName(d.suite_name || '');
              setParcelId(d.parcel_id || '');
              setOwnerName(d.owner_name || '');
              if (d.contractor_id || d.contractor_name || d.contractor_license) {
                setPerformedBy('contractor');
                setContractorId(d.contractor_id ? String(d.contractor_id) : '');
                setContractorName(d.contractor_name || '');
                setContractorLicense(d.contractor_license || '');
                setManualContractor(!d.contractor_id);
              } else {
                setPerformedBy('owner');
              }
              setProjectDesc(d.project_description || '');
              setEstValue(d.estimated_value || '');
              setProjectName(d.project_name || '');
              setCustomData(d.custom_data || {});
              setAcceptedTerms(Boolean(d.accepted_terms));
              const prerequisite = (d.linked_permits || []).find((l) => l.direction === 'prerequisite');
              if (prerequisite) {
                setSavedPrerequisite(prerequisite);
                setPrerequisitePermitId(String(prerequisite.permit_id));
              }
              setDraftDocs((d.documents || []).filter((doc) => !doc.is_superseded).map((doc) => doc.doc_category || ''));
            }
          })
          .catch((e) => showToast(e.message, 'error'));
      }
      const raw = sessionStorage.getItem(PERMIT_PREFILL_STORAGE_KEY);
      if (raw) {
        sessionStorage.removeItem(PERMIT_PREFILL_STORAGE_KEY);
        const pf = JSON.parse(raw);
        if (pf.project_name) setProjectName(pf.project_name);
        if (pf.property_address) setPropertyAddress(pf.property_address);
        if (pf.parcel_id) setParcelId(pf.parcel_id);
        if (pf.owner_name) setOwnerName(pf.owner_name);
        if (pf.applicant_name) setApplicantName(pf.applicant_name);
        if (pf.applicant_email) setApplicantEmail(pf.applicant_email);
        if (pf.applicant_phone) setApplicantPhone(pf.applicant_phone);
        if (pf.prerequisite_permit_id) setPrerequisitePermitId(String(pf.prerequisite_permit_id));
      }
    } catch {}
  }, [initialTypeId, initialUseId, showToast, forSomeoneElse, contractorsOn]);

  useEffect(() => {
    if (me?.email && !forSomeoneElse) {
      setApplicantEmail(prev => prev || me.email.trim());
    }
  }, [me?.email, forSomeoneElse]);

  const [surveyNotice, setSurveyNotice] = useState(null);
  useEffect(() => {
    const addr = propertyAddress.trim();
    const pid = parcelId.trim();
    if (addr.length < 4 && !pid) {
      setSurveyNotice(null);
      return undefined;
    }
    let active = true;
    const timer = setTimeout(() => {
      const qs = new URLSearchParams();
      if (addr) qs.set('address', addr);
      if (pid) qs.set('parcel_id', pid);
      api(`/api/permits/surveys/lookup?${qs.toString()}`)
        .then((res) => { if (active) setSurveyNotice(res?.count > 0 ? res.latest : null); })
        .catch(() => { if (active) setSurveyNotice(null); });
    }, 300);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [propertyAddress, parcelId]);

  const selectedType = useMemo(
    () => (catalog.types || []).find(t => String(t.id) === String(typeId)) || null,
    [catalog.types, typeId],
  );
  const isAnnualLicense = selectedType?.kind === 'annual_license';
  const reqFields = useMemo(
    () => new Set(selectedType?.required_fields || (isAnnualLicense ? [] : ['property_address'])),
    [selectedType, isAnnualLicense],
  );
  const isReq = (f) => reqFields.has(f);

  const availableUses = useMemo(
    () => (catalog.uses || []).filter(u => String(u.permit_type_id) === String(typeId)),
    [catalog.uses, typeId],
  );

  const bucketUses = useMemo(() => {
    const bucket = PROJECT_CATEGORIES.find((b) => b.id === activeBucket);
    if (!bucket) return [];
    const typeNames = new Map((catalog.types || []).map((t) => [t.id, t.name]));
    const uses = catalog.uses || [];
    const byName = uses.filter((u) => bucket.match.test(u.name));
    return byName.length ? byName : uses.filter((u) => bucket.match.test(typeNames.get(u.permit_type_id) || ''));
  }, [activeBucket, catalog.types, catalog.uses]);

  const selectedUse = useMemo(
    () => availableUses.find(u => String(u.id) === String(useId)) || null,
    [availableUses, useId],
  );

  const addFiles = (files) => {
    const list = Array.from(files || []);
    if (!list.length) return;
    setQueuedDocs(prev => [...prev, ...list.map(file => ({ file, category: docCategory }))]);
  };

  const saveOrSubmit = async (asDraft) => {
    if (submitting) return;
    if (!typeId || !useId) {
      setErr('Choose a permit type and what the permit is for first.');
      return;
    }
    const missing = missingDocuments(
      selectedUse,
      [...draftDocs, ...queuedDocs.map((q) => q.category)],
      performedBy === 'contractor' && contractorCheck?.contractor?.coi_on_file,
    );
    if (!asDraft && !submittedPermit && missing.length > 0 && !(await confirmAction({
      message: `This application is missing: ${missing.join(', ')}. The city cannot finish its review without ${missing.length === 1 ? 'it' : 'them'}. You can submit now and add documents later.`,
      confirmLabel: 'Submit Without Documents',
    }))) return;
    setErr('');
    setSubmitting(true);
    if (!forSomeoneElse) saveKnownContact({ name: applicantName, email: applicantEmail, phone: applicantPhone });
    try {
      const payload = {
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
      let saved;
      if (submittedPermit) {
        saved = submittedPermit;
      } else if (draftId) {
        saved = await api(`/api/permits/${draftId}/draft`, {
          method: 'PATCH',
          body: JSON.stringify(prerequisitePermitId === String(savedPrerequisite?.permit_id ?? '')
            ? payload
            : { ...payload, prerequisite_permit_id: prerequisitePermitId ? Number(prerequisitePermitId) : null }),
        });
        setSavedPrerequisite((saved.linked_permits || []).find((l) => l.direction === 'prerequisite') || null);
      } else {
        // With documents to attach, start as a draft: if an upload fails the application
        // is not submitted without it, and trying again continues the same record.
        const startAsDraft = asDraft || queuedDocs.length > 0;
        saved = await api('/api/permits', {
          method: 'POST',
          body: JSON.stringify({
            ...payload,
            prerequisite_permit_id: prerequisitePermitId ? Number(prerequisitePermitId) : null,
            save_as_draft: startAsDraft,
          }),
        });
        if (startAsDraft) {
          setDraftId(saved.id);
          setDraftNumber(saved.permit_number || '');
          setSavedPrerequisite((saved.linked_permits || []).find((l) => l.direction === 'prerequisite') || null);
        } else {
          setSubmittedPermit(saved);
        }
      }
      for (const item of queuedDocs) {
        const fd = new FormData();
        fd.append('file', item.file);
        fd.append('doc_category', item.category);
        try {
          await api(`/api/permits/${saved.id}/documents`, { method: 'POST', body: fd });
        } catch (error) {
          throw new Error(`"${item.file.name}" could not be uploaded: ${error.message} Your ${correcting ? 'changes to' : 'application is saved as draft'} ${saved.permit_number}${correcting ? ' are saved' : ''}. Remove the file or try again.`, { cause: error });
        }
        setQueuedDocs((prev) => prev.filter((q) => q !== item));
        setDraftDocs((prev) => [...prev, item.category]);
      }
      if (!asDraft && (draftId || queuedDocs.length > 0)) {
        saved = await api(`/api/permits/${saved.id}/${correcting ? 'resubmit' : 'submit'}`, { method: 'POST' });
        setSubmittedPermit(saved);
      }
      showToast(
        asDraft
          ? (correcting ? `Changes to ${saved.permit_number} saved; send it back when you are done` : `Draft ${saved.permit_number} saved`)
          : `Permit ${saved.permit_number} ${correcting ? 'sent back to the city' : 'submitted'}`,
        'ok',
      );
      onNavigate(forSomeoneElse && !asDraft ? `#permits-review/${saved.id}` : '#my-permits');
    } catch (error) {
      setErr(error.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    await saveOrSubmit(false);
  };

  return (
    <section ref={keepRef} id="section-permits-apply">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>
          {correcting ? `Correct Application ${draftNumber}` : draftId ? `Resume Draft ${draftNumber}` : 'Apply for a Permit'}
        </h1>
        <a href="/permits" target="_blank" rel="noreferrer" className="btn sm">View Public Permits Page<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      {forSomeoneElse && (
        <div className="card" style={{ background: '#eff6ff', border: '1px solid #bfdbfe' }}>
          <strong>Entering an application for someone else.</strong>{' '}
          Use the applicant&rsquo;s own name, email and phone. If they have an account with that verified email, the permit
          appears under their My Permits. If not, it appears once they create an account and verify the address.
        </div>
      )}

      {catalog.settings?.required_documents_note && (
        <div className="card" style={{ background: '#f8fafc' }}>
          <h2 style={{ marginBottom: '.45rem' }}>Required Documents &amp; Instructions</h2>
          <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: '.9rem', color: '#334e68' }}>
            {catalog.settings.required_documents_note}
          </pre>
        </div>
      )}

      <ol className="step-pills" aria-label="Application progress">
        <li className={`step-pill ${typeId && useId ? 'done' : 'active'}`}>1. Permit Type</li>
        <li className={`step-pill ${(propertyAddress.trim() || isAnnualLicense) && projectDesc.trim() ? 'done' : (typeId && useId ? 'active' : '')}`}>2. Property &amp; Details</li>
        <li className={`step-pill ${acceptedTerms ? 'done' : ((propertyAddress.trim() || isAnnualLicense) && projectDesc.trim() ? 'active' : '')}`}>3. Documents &amp; Submit</li>
      </ol>

      <div className="permit-apply-layout">
      <div className="card" style={{ overflow: 'visible', marginBottom: 0 }}>
        {!correcting && <div style={{ marginBottom: '1rem', paddingBottom: '.9rem', borderBottom: '1px solid var(--cd-border)' }}>
          <h2 style={{ margin: '0 0 .35rem', fontSize: '1.05rem' }}>What Are You Trying to Do?</h2>
          <p className="muted" style={{ margin: '0 0 .65rem', fontSize: '.86rem' }}>
            Pick a project category or describe what you are building — we will show the permits that fit.
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '.55rem', marginBottom: '.65rem' }}>
            {PROJECT_CATEGORIES.map((b) => (
              <button
                key={b.id}
                type="button"
                onClick={() => {
                  setActiveBucket(b.id);
                  setGoalHint('');
                }}
                style={{
                  textAlign: 'left',
                  padding: '.6rem .75rem',
                  borderRadius: 8,
                  border: activeBucket === b.id ? '2px solid var(--cd-primary)' : '1px solid var(--cd-border-interactive, #64748b)',
                  background: activeBucket === b.id ? 'var(--cd-tint)' : '#f8fafc',
                  color: '#1f2933',
                  cursor: 'pointer',
                }}
              >
                <div style={{ fontWeight: 700, fontSize: '.88rem', marginBottom: '.2rem' }}>{b.title}</div>
                <div className="muted" style={{ fontSize: '.8rem', lineHeight: 1.35 }}>{b.examples}</div>
              </button>
            ))}
          </div>
          <div className="row" style={{ gap: '.5rem', alignItems: 'center' }}>
            <input
              aria-label="Describe your project to find the right permit"
              placeholder="Not sure? Describe your project (e.g., Put up a 6-foot cedar fence along my back lot line)"
              value={projectGoal}
              onChange={(e) => setProjectGoal(e.target.value)}
              style={{ flex: 1, minWidth: 220 }}
            />
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                const q = projectGoal.trim().toLowerCase();
                if (!q) return;
                const words = q.split(/[^a-z0-9]+/).filter((w) => w.length >= 3);
                let best = null;
                let bestScore = 0;
                for (const u of catalog.uses || []) {
                  const tName = (catalog.types || []).find((t) => t.id === u.permit_type_id)?.name || '';
                  const hay = `${tName} ${u.name} ${u.description || ''}`.toLowerCase();
                  let score = 0;
                  for (const w of words) {
                    if (hay.includes(w)) score += w.length;
                  }
                  if (q.includes('fence') && /fence.*under 7|fence/i.test(u.name)) score += 10;
                  if (q.includes('shed') && /shed/i.test(u.name)) score += 10;
                  if (q.includes('canoe') || q.includes('kayak')) {
                    if (/canoe|kayak/i.test(u.name)) score += 12;
                  }
                  if (score > bestScore) {
                    bestScore = score;
                    best = u;
                  }
                }
                if (best) {
                  setTypeId(String(best.permit_type_id));
                  setUseId(String(best.id));
                  if (!projectDesc.trim()) setProjectDesc(projectGoal.trim());
                  setGoalHint(`Matched permit: ${best.name}`);
                } else {
                  setGoalHint('No exact match found — please choose a permit type and use below.');
                }
              }}
            >
              Find Right Permit
            </button>
          </div>
          {bucketUses.length > 0 && (
            <div role="group" aria-label="Matching permits" className="actions" style={{ marginTop: '.65rem' }}>
              {bucketUses.map((u) => (
                <button
                  key={u.id}
                  type="button"
                  className={`btn sm${String(u.id) === useId ? ' primary' : ''}`}
                  aria-pressed={String(u.id) === useId}
                  onClick={() => {
                    setTypeId(String(u.permit_type_id));
                    setUseId(String(u.id));
                    setGoalHint(`Selected: ${u.name}`);
                  }}
                >
                  {u.name}
                </button>
              ))}
            </div>
          )}
          {goalHint && (
            <div className="muted" style={{ fontSize: '.82rem', marginTop: '.35rem' }} role="status">
              {goalHint}
            </div>
          )}
        </div>}
        <form onSubmit={handleSubmit}>
          {correcting && (
            <p style={{ marginTop: 0 }}>
              <strong>{correctingName}</strong>
              <span className="muted"> · To change the permit type, contact the city.</span>
            </p>
          )}
          {!correcting && <div className="row" style={{ marginBottom: '.85rem' }}>
            <div className="field" style={{ flex: 1, minWidth: '220px' }}>
              <label htmlFor="permit-type-sel">Permit Type (required)</label>
              <select
                id="permit-type-sel"
                required
                value={typeId}
                onChange={(e) => {
                  const nextType = e.target.value;
                  setTypeId(nextType);
                  const typeUses = (catalog.uses || []).filter(u => String(u.permit_type_id) === nextType);
                  setUseId(typeUses.length === 1 ? String(typeUses[0].id) : '');
                }}
              >
                <option value="">Choose a permit type…</option>
                {(catalog.types || []).map(t => (
                  <option key={t.id} value={t.id}>{t.name}</option>
                ))}
              </select>
            </div>
            <div className="field" style={{ flex: 2, minWidth: '260px' }}>
              <label htmlFor="permit-use-sel">Permit Application / Use (required)</label>
              <select id="permit-use-sel" required value={useId} disabled={!typeId} onChange={(e) => setUseId(e.target.value)}>
                <option value="">{typeId ? 'Choose what the permit is for…' : 'Choose a permit type first'}</option>
                {availableUses.map(u => (
                  <option key={u.id} value={u.id}>{u.name}{upfrontFeeCents(selectedType, u) == null && u.fee_amount ? ` (${u.fee_amount})` : ''}</option>
                ))}
              </select>
            </div>
          </div>}

          {selectedType?.sold_by_spot && (
            <div role="alert" style={{ marginBottom: '.85rem' }}>
              This permit comes with a reserved spot, so there is no application here.{' '}
              <a href="/calendar">Choose your spot</a> to get it.
            </div>
          )}

          {selectedUse && (selectedUse.requires_coi || selectedUse.requires_plans || selectedUse.requires_survey) && (
            <div className="muted" style={{ fontSize: '.86rem', marginBottom: '.85rem' }}>
              <strong>Checklist for this permit:</strong>{' '}
              {[
                selectedUse.requires_coi && 'Certificate of Insurance',
                selectedUse.requires_plans && 'Design Plans',
                selectedUse.requires_survey && 'Land Survey / Photos',
              ].filter(Boolean).join(' · ')}
            </div>
          )}

          {!isAnnualLicense && (
            <div className="row" style={{ marginBottom: '.75rem', alignItems: 'flex-end' }}>
              <div className="field" style={{ flex: 2, minWidth: '220px' }}>
                <label htmlFor="perm-parcel-lookup">Parcel Lookup (optional — search saved parcels)</label>
                <ParcelAutocompleteInput
                  id="perm-parcel-lookup"
                  type="search"
                  placeholder="Search by Parcel ID, Address, or Owner..."
                  value={parcelSearch}
                  onChange={setParcelSearch}
                  listboxLabel="Matching saved parcels"
                  onSelect={(pr) => {
                    if (pr.address) setPropertyAddress(pr.address);
                    if (pr.building_name) setBuildingName(pr.building_name);
                    if (pr.suite_name) setSuiteName(pr.suite_name);
                    if (pr.parcel_id) setParcelId(pr.parcel_id);
                    if (pr.owner_name) setOwnerName(pr.owner_name);
                    setParcelSearch(pr.address || pr.parcel_id || '');
                  }}
                />
              </div>
            </div>
          )}

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 2, minWidth: '220px' }}>
              <label htmlFor="perm-app-name">Applicant Full Name (required)</label>
              <input id="perm-app-name" autoComplete="name" required value={applicantName} onChange={(e) => setApplicantName(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '180px' }}>
              <label htmlFor="perm-app-email">Email{isReq('applicant_email') ? ' (required)' : ''}</label>
              <input id="perm-app-email" type="email" autoComplete="email" required={isReq('applicant_email')} value={applicantEmail} onChange={(e) => setApplicantEmail(e.target.value)} aria-describedby="perm-app-email-help" />
              <span id="perm-app-email-help" className="muted" style={{ fontSize: '.78rem' }}>
                {forSomeoneElse ? 'Updates about this permit are sent to this address.' : <>Email updates go to your account&rsquo;s verified address.</>}
              </span>
            </div>
            <div className="field" style={{ flex: 1, minWidth: '160px' }}>
              <label htmlFor="perm-app-phone">Phone{isReq('applicant_phone') ? ' (required)' : ''}</label>
              <input id="perm-app-phone" type="tel" autoComplete="tel" required={isReq('applicant_phone')} value={applicantPhone} onChange={(e) => setApplicantPhone(e.target.value)} />
            </div>
          </div>

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 2, minWidth: '240px' }}>
              <label htmlFor="perm-prop-addr">
                {isAnnualLicense ? 'Location / Rack / Resident Address' : 'Land Address'}{isReq('property_address') ? ' (required)' : ' (optional)'}
              </label>
              <input
                id="perm-prop-addr"
                required={isReq('property_address')}
                placeholder={isAnnualLicense ? 'e.g. Park Rack #4 or 101 Main St' : 'e.g. 101 Main St'}
                value={propertyAddress}
                onChange={(e) => setPropertyAddress(e.target.value)}
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '150px' }}>
              <label htmlFor="perm-bldg">{isAnnualLicense ? 'Beach / Zone' : 'Building Name'}{isReq('building_name') ? ' (required)' : ''}</label>
              <input id="perm-bldg" required={isReq('building_name')} value={buildingName} onChange={(e) => setBuildingName(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '120px' }}>
              <label htmlFor="perm-suite">{isAnnualLicense ? 'Rack / Slot / Tag #' : 'Suite / Unit ID'}{isReq('suite_name') ? ' (required)' : ''}</label>
              <input id="perm-suite" required={isReq('suite_name')} value={suiteName} onChange={(e) => setSuiteName(e.target.value)} />
            </div>
          </div>

          {surveyNotice && (
            <div
              role="status"
              style={{
                background: '#eff6ff',
                border: '1px solid #93c5fd',
                color: '#1e3a8a',
                borderRadius: 6,
                padding: '.55rem .75rem',
                fontSize: '.86rem',
                marginBottom: '.75rem',
              }}
            >
              City Hall has a {surveyNotice.year || 'recent'} {(surveyNotice.survey_type || 'property').replace('_', ' ')} survey on file for this property—check with staff before ordering a new one.
            </div>
          )}

          {(!isAnnualLicense || isReq('parcel_id') || isReq('owner_name') || isReq('estimated_value') || isReq('contractor_name') || isReq('contractor_license')) && (
            <>
              <div className="row" style={{ marginBottom: '.75rem' }}>
                <div className="field" style={{ flex: 1, minWidth: '160px' }}>
                  <label htmlFor="perm-parcel">Parcel Number{isReq('parcel_id') ? ' (required)' : ''}</label>
                  <input id="perm-parcel" required={isReq('parcel_id')} value={parcelId} onChange={(e) => setParcelId(e.target.value)} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: '180px' }}>
                  <div className="between" style={{ gap: '.5rem', marginBottom: '.25rem' }}>
                    <label htmlFor="perm-owner" style={{ margin: 0 }}>Owner Name{isReq('owner_name') ? ' (required)' : ''}</label>
                    {(applicantName.trim() || initialContact.name) && ownerName.trim() !== (applicantName.trim() || initialContact.name) && (
                      <button
                        type="button"
                        className="link-btn"
                        style={{ fontSize: '.78rem' }}
                        onClick={() => setOwnerName(applicantName.trim() || initialContact.name)}
                      >
                        Use my name
                      </button>
                    )}
                  </div>
                  <input id="perm-owner" autoComplete="name" required={isReq('owner_name')} value={ownerName} onChange={(e) => setOwnerName(e.target.value)} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: '150px' }}>
                  <label htmlFor="perm-value">Estimated Project Value{isReq('estimated_value') ? ' (required)' : ''}</label>
                  <input id="perm-value" required={isReq('estimated_value')} placeholder="e.g. $15,000" value={estValue} onChange={(e) => setEstValue(e.target.value)} />
                </div>
              </div>

              {!isReq('contractor_name') && !isReq('contractor_license') && (
                <div className="actions" role="group" aria-label="Work performed by" style={{ marginBottom: '.65rem' }}>
                  <button aria-pressed={performedBy === 'contractor'}
                    type="button"
                    className={`btn sm${performedBy === 'contractor' ? ' primary' : ''}`}
                    onClick={() => setPerformedBy('contractor')}
                  >
                    Performed by Contractor
                  </button>
                  <button aria-pressed={performedBy === 'owner'}
                    type="button"
                    className={`btn sm${performedBy === 'owner' ? ' primary' : ''}`}
                    onClick={() => {
                      setPerformedBy('owner');
                      setOwnerName(prev => prev.trim() || applicantName.trim() || initialContact.name);
                      setContractorId('');
                      setContractorName('');
                      setContractorLicense('');
                      setContractorCheck(null);
                    }}
                  >
                    Owner / Self-Performed
                  </button>
                </div>
              )}

              {performedBy === 'contractor' && (
                <>
                  {registeredContractors.length > 0 && !manualContractor ? (
                    <div style={{ marginBottom: '.75rem' }}>
                      <div className="between" style={{ marginBottom: '.25rem', gap: '.5rem', flexWrap: 'wrap' }}>
                        <label htmlFor="perm-contractor-select" style={{ margin: 0 }}>
                          Select Registered Contractor{isReq('contractor_name') || isReq('contractor_license') ? ' (required)' : ''}
                        </label>
                        <button
                          type="button"
                          className="link-btn"
                          style={{ fontSize: '.82rem' }}
                          onClick={() => {
                            setManualContractor(true);
                            setContractorId('');
                            setContractorCheck(null);
                          }}
                        >
                          Contractor not listed? Enter manually
                        </button>
                      </div>
                      <select
                        id="perm-contractor-select"
                        value={contractorId}
                        required={isReq('contractor_name') || isReq('contractor_license')}
                        onChange={async (e) => {
                          const val = e.target.value;
                          setContractorId(val);
                          setContractorCheck(null);
                          if (!val) {
                            contractorSeqRef.current += 1;
                            setContractorName('');
                            setContractorLicense('');
                            setContractorCheck(null);
                            return;
                          }
                          const match = registeredContractors.find((c) => String(c.id) === val);
                          if (match) {
                            setContractorName(match.business_name || '');
                            setContractorLicense(match.license_number || '');
                          }
                          const seq = ++contractorSeqRef.current;
                          const res = contractorsOn && await api(`/api/permits/contractors/check?contractor_id=${encodeURIComponent(val)}`).catch(() => null);
                          if (seq === contractorSeqRef.current) setContractorCheck(res);
                        }}
                      >
                        <option value="">— Choose a registered contractor —</option>
                        {registeredContractors.map((c) => (
                          <option key={c.id} value={String(c.id)}>
                            {c.business_name} ({c.license_number}){c.coi_on_file ? ' · COI on File' : ''}
                          </option>
                        ))}
                      </select>
                      {contractorId && (
                        <div
                          style={{
                            marginTop: '.5rem',
                            padding: '.55rem .75rem',
                            borderRadius: '6px',
                            border: '1px solid var(--cd-border)',
                            background: '#f8fafc',
                            fontSize: '.86rem',
                          }}
                        >
                          <div>
                            <strong>{contractorName}</strong> &middot; License <code>{contractorLicense}</code>
                          </div>
                          {contractorCheck?.matched && contractorCheck.compliant && (
                            <div style={{ fontSize: '.8rem', color: '#15803d', marginTop: 3 }}>
                              Verified Active (COI Exp: {formatDateOnly(contractorCheck.contractor?.insurance_expires_at, 'On file')}
                              {contractorCheck.contractor?.coi_on_file ? ' · COI Document Linked' : ''})
                            </div>
                          )}
                          {contractorCheck?.matched && !contractorCheck.compliant && (
                            <div style={{ fontSize: '.8rem', color: '#b45309', marginTop: 3, fontWeight: 600 }}>
                              Compliance Warning (must be resolved before permit issuance): {contractorCheck.issues.join('; ')}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div style={{ marginBottom: '.75rem' }}>
                      {registeredContractors.length > 0 && (
                        <div style={{ marginBottom: '.4rem' }}>
                          <button
                            type="button"
                            className="link-btn"
                            style={{ fontSize: '.82rem' }}
                            onClick={() => {
                              setManualContractor(false);
                              setContractorId('');
                              setContractorName('');
                              setContractorLicense('');
                              setContractorCheck(null);
                            }}
                          >
                            &larr; Pick from registered contractors
                          </button>
                        </div>
                      )}
                      <div className="row">
                        <div className="field" style={{ flex: 1, minWidth: '200px' }}>
                          <label htmlFor="perm-contractor">Contractor Name{isReq('contractor_name') ? ' (required)' : ' (if applicable)'}</label>
                          <input id="perm-contractor" required={isReq('contractor_name')} value={contractorName} onChange={(e) => setContractorName(e.target.value)} />
                        </div>
                        <div className="field" style={{ flex: 1, minWidth: '180px' }}>
                          <label htmlFor="perm-license">Contractor State License #{isReq('contractor_license') ? ' (required)' : ''}</label>
                          <input
                            id="perm-license"
                            required={isReq('contractor_license')}
                            placeholder="e.g. MN-GC-40821"
                            value={contractorLicense}
                            onChange={(e) => {
                              contractorSeqRef.current += 1;
                              setContractorCheck(null);
                              setContractorLicense(e.target.value);
                            }}
                            onBlur={async (e) => {
                              const typed = e.target.value.trim();
                              if (!typed) return;
                              const seq = ++contractorSeqRef.current;
                              const res = contractorsOn && await api(`/api/permits/contractors/check?license=${encodeURIComponent(typed)}`).catch(() => null);
                              if (seq === contractorSeqRef.current) setContractorCheck(res);
                            }}
                          />
                        </div>
                      </div>
                      {contractorCheck?.matched && !contractorCheck.compliant && (
                        <div role="status" style={{ fontSize: '.8rem', color: '#92400e', marginTop: 3, fontWeight: 600 }}>
                          Compliance Warning (must be resolved before permit issuance): {contractorCheck.issues.join('; ')}
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}
            </>
          )}

          <div className="row" style={{ marginBottom: '.85rem' }}>
            <div className="field" style={{ flex: 1 }}>
              <label htmlFor="perm-project-name">Project Name (optional, groups related permits)</label>
              <input
                id="perm-project-name"
                placeholder="e.g. 2026 Smith Lakeside Garage & Variance"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
              />
            </div>
            {!correcting && <div className="field" style={{ flex: 1 }}>
              <label htmlFor="perm-prereq">Prerequisite / Enabling Permit (optional)</label>
              <select
                id="perm-prereq"
                value={prerequisitePermitId}
                onChange={(e) => setPrerequisitePermitId(e.target.value)}
              >
                <option value="">None (standalone permit)</option>
                {[
                  ...(savedPrerequisite && !linkCandidates.some((c) => c.id === savedPrerequisite.permit_id)
                    ? [{ ...savedPrerequisite, id: savedPrerequisite.permit_id }] : []),
                  ...linkCandidates.filter((c) => c.id !== draftId),
                ].map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.permit_number} — {c.permit_type_name} ({formatStatusLabel(c.status)}){c.project_name ? ` [${c.project_name}]` : ''}
                  </option>
                ))}
              </select>
            </div>}
          </div>

          <div className="field" style={{ marginBottom: '.85rem' }}>
            <label htmlFor="perm-desc">
              {isAnnualLicense ? 'Vessel / Item Details (make, color, length, notes)' : 'Project Description / Scope of Work'}{isReq('project_description') ? ' (required)' : ''}
            </label>
            <textarea
              id="perm-desc"
              rows={3}
              required={isReq('project_description')}
              placeholder={isAnnualLicense ? 'e.g., 12ft blue kayak, rack #4...' : 'e.g., 183 Wildwood Ave — Replace 12x16 rear cedar deck, 10 ft from back lot line'}
              value={projectDesc}
              onChange={(e) => setProjectDesc(e.target.value)}
            />
          </div>

          {(selectedType?.custom_fields || []).length > 0 && (
            <div style={{ marginBottom: '1rem' }}>
              <CustomFieldsRenderer
                fields={selectedType.custom_fields}
                value={customData}
                onChange={setCustomData}
              />
            </div>
          )}

          <div className="field" style={{ marginBottom: '.9rem' }}>
            <span style={{ fontWeight: 600, fontSize: '.86rem' }}>Upload Supporting Documents (COI, Design Plans, Survey)</span>
            <div className="row" style={{ marginBottom: '.4rem', alignItems: 'center' }}>
              <select aria-label="Document category" value={docCategory} onChange={(e) => setDocCategory(e.target.value)} style={{ width: 'auto' }}>
                <option value="Certificate of Insurance">Certificate of Insurance</option>
                <option value="Design Plans">Design Plans</option>
                <option value="Land Survey / Photos">Land Survey / Photos</option>
                <option value="Other">Other</option>
              </select>
              <button type="button" className="btn sm" onClick={() => fileRef.current?.click()}>Select Files</button>
              <input
                ref={fileRef}
                type="file"
                multiple
                hidden
                onChange={(e) => { addFiles(e.target.files); e.target.value = ''; }}
              />
            </div>
            <div
              className={`drop-zone${dropActive ? ' file-drag-over' : ''}`}
              onDragOver={(e) => { e.preventDefault(); setDropActive(true); }}
              onDragLeave={() => setDropActive(false)}
              onDrop={(e) => { e.preventDefault(); setDropActive(false); addFiles(e.dataTransfer?.files); }}
            >
              Drag &amp; drop supporting documents here (tagged as &ldquo;{docCategory}&rdquo;)
            </div>
            {queuedDocs.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.4rem', marginTop: '.45rem' }}>
                {queuedDocs.map((q, idx) => (
                  <span key={`${q.file.name}-${idx}`} className="badge neutral" style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
                    <span>[{q.category}] {q.file.name} ({formatSize(q.file.size)})</span>
                    <button
                      type="button"
                      aria-label={`Remove ${q.file.name}`}
                      style={{ border: 0, background: 'transparent', cursor: 'pointer', fontWeight: 700, minWidth: 24, minHeight: 24, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: 0, lineHeight: 1 }}
                      onClick={() => setQueuedDocs(prev => prev.filter((_, i) => i !== idx))}
                    >
                      &times;
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginBottom: '1rem', cursor: 'pointer' }}>
            <input type="checkbox" style={{ width: 'auto' }} checked={acceptedTerms} onChange={(e) => setAcceptedTerms(e.target.checked)} />
            <span>
              {forSomeoneElse
                ? 'The applicant has certified that the information and documents provided are accurate and that all contractors hold valid licenses.'
                : 'I certify that the information and documents provided are accurate and that all contractors hold valid licenses.'}
            </span>
          </label>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.6rem' }}>
            <BusyButton type="submit" className="btn primary" busy={submitting} unavailable={selectedType?.sold_by_spot}>
              {submitting ? 'Submitting…' : correcting ? 'Send Back to City' : 'Submit Permit Application'}
            </BusyButton>
            <BusyButton
              type="button"
              className="btn"
              busy={submitting}
              unavailable={selectedType?.sold_by_spot}
              onClick={() => saveOrSubmit(true)}
            >
              {submitting ? 'Saving…' : correcting ? 'Save for Later' : 'Save Draft'}
            </BusyButton>
          </div>
          {err && <div className="error-msg" role="alert">{err}</div>}
        </form>
      </div>

      <aside className="card permit-summary-card" aria-label="Application Summary" style={{ background: '#f8fafc', marginBottom: 0 }}>
        <h2 style={{ margin: '0 0 .75rem', fontSize: '1.02rem' }}>Application Summary</h2>
        <dl style={{ margin: 0, display: 'grid', gap: '.6rem', fontSize: '.9rem' }}>
          <div>
            <dt className="muted" style={{ fontSize: '.78rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Permit Category</dt>
            <dd style={{ margin: '.15rem 0 0', fontWeight: 600 }}>{selectedType?.name || 'Select a permit type'}</dd>
          </div>
          <div>
            <dt className="muted" style={{ fontSize: '.78rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Application / Use</dt>
            <dd style={{ margin: '.15rem 0 0', fontWeight: 600 }}>{selectedUse?.name || 'Select a use'}</dd>
          </div>
          <div>
            <dt className="muted" style={{ fontSize: '.78rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Fee Schedule</dt>
            <dd style={{ margin: '.15rem 0 0', fontWeight: 600, color: 'var(--cd-primary)' }}>
              {applicationFeeText(selectedType, selectedUse)}
            </dd>
          </div>
          <div>
            <dt className="muted" style={{ fontSize: '.78rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Attachments</dt>
            <dd style={{ margin: '.2rem 0 0' }}>
              {selectedUse && (selectedUse.requires_plans || selectedUse.requires_coi || selectedUse.requires_survey) ? (
                <ul style={{ margin: 0, paddingLeft: '1.15rem', display: 'grid', gap: '.2rem' }}>
                  {selectedUse.requires_plans && <li>Design Plans</li>}
                  {selectedUse.requires_coi && <li>Certificate of Insurance</li>}
                  {selectedUse.requires_survey && <li>Land Survey / Photos</li>}
                </ul>
              ) : (
                <span className="muted">Optional supporting documents</span>
              )}
              <div className="muted" style={{ fontSize: '.82rem', marginTop: '.35rem' }}>
                {queuedDocs.length} {queuedDocs.length === 1 ? 'file' : 'files'} attached
              </div>
            </dd>
          </div>
        </dl>
      </aside>
      </div>
    </section>
  );
}
