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

import { useSearchParams } from 'react-router';
import React, { useMemo, useRef, type FormEvent } from 'react';
import LoadError from '../../core/LoadError.jsx';
import { useFeature } from '../../core/features.js';
import { hasPermission } from '../../core/api.js';
import { loadKnownContact } from '../../core/contactPrefill.js';
import FormError from '../../core/FormError.jsx';
import { useToast } from '../../core/toast.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import RequiredMark from '../../core/RequiredMark.jsx';
import ApplicantFields from './apply/ApplicantFields.jsx';
import ApplicationSummary from './apply/ApplicationSummary.jsx';
import ApplicationSection from './apply/ApplicationSection.jsx';
import ApplyIntro, { ApplySteps } from './apply/ApplyIntro.jsx';
import CheckAnswers from './apply/CheckAnswers.jsx';
import ContractorSection from './apply/ContractorSection.jsx';
import LocationFields from './apply/LocationFields.jsx';
import OwnerFields from './apply/OwnerFields.jsx';
import { PermitNotices, TypeAndUseSelects } from './apply/PermitTypeFields.jsx';
import ProjectDetails from './apply/ProjectDetails.jsx';
import ProjectFinder from './apply/ProjectFinder.jsx';
import SubmitSection from './apply/SubmitSection.jsx';
import SupportingDocuments from './apply/SupportingDocuments.jsx';
import { applicationAnswers } from './apply/applicationAnswers.js';
import { applicationLabels, certification } from './apply/applicationLabels.js';
import { formMissingDocuments } from './apply/missingDocuments.js';
import { useAnswerCheck } from './apply/useAnswerCheck.js';
import { useApplicationFields } from './apply/useApplicationFields.js';
import { useLoadApplication } from './apply/useLoadApplication.js';
import { useSaveApplication } from './apply/useSaveApplication.js';
import { useSurveyNotice } from './apply/useSurveyNotice.js';
import type { UserPayload } from '../../core/types.js';
import type { CatalogType, CatalogUse } from './types.js';

/** The chosen type and use, and what the type requires. */
function useSelection(catalog: { types?: CatalogType[]; uses?: CatalogUse[] }, typeId: number | string, useId: number | string) {
  const selectedType = useMemo(
    () => (catalog.types || []).find(t => String(t.id) === String(typeId)) || null,
    [catalog.types, typeId],
  );
  const isAnnualLicense = selectedType?.kind === 'annual_license';
  const reqFields = useMemo(() => {
    const fields = new Set(selectedType?.required_fields || (isAnnualLicense ? [] : ['property_address']));
    // The fee of such a type is worked out from the value.
    if (selectedType?.pricing_mode === 'valuation') fields.add('estimated_value');
    return fields;
  }, [selectedType, isAnnualLicense]);
  const isReq = (f: string) => reqFields.has(f);

  const availableUses = useMemo(
    () => (catalog.uses || []).filter(u => String(u.permit_type_id) === String(typeId)),
    [catalog.uses, typeId],
  );

  const selectedUse = useMemo(
    () => availableUses.find(u => String(u.id) === String(useId)) || null,
    [availableUses, useId],
  );
  return { selectedType, selectedUse, availableUses, isAnnualLicense, isReq };
}

// Parcel, owner and value: an annual license asks for them only when its type requires one.
const PROPERTY_FIELDS = ['parcel_id', 'owner_name', 'estimated_value', 'contractor_name', 'contractor_license'];

/** A draft entered from the queue waits under My Permits, which not all staff have. */
const canSaveDraft = (me: UserPayload | null, fromQueue?: boolean) => !fromQueue || hasPermission(me, 'permits.submit');

interface PermitApplyPageProps {
  /** Opened from the review queue: staff go back there, and not to My Permits. */
  fromQueue?: boolean;
  onNavigate: (section: string) => void;
  me?: UserPayload | null;
}

export default function PermitApplyPage({ fromQueue, onNavigate, me = null }: PermitApplyPageProps) {
  const keepRef = useKeepFocus();
  // A link from the city's pages names what is applied for.
  const [chosen] = useSearchParams();
  // Staff enter applications for other people, so nothing of their own is filled in.
  const forSomeoneElse = hasPermission(me, 'permits.manage');
  const initialContact = useMemo(
    () => (forSomeoneElse ? { name: '', email: '', phone: '' } : loadKnownContact(me)),
    [me, forSomeoneElse],
  );
  const { form: typed, setters } = useApplicationFields(initialContact);
  const contractorsOn = useFeature('licensing', 'contractors');
  const contractorSeqRef = useRef(0);
  const showToast = useToast();
  const { catalog, linkCandidates, registeredContractors, failed } = useLoadApplication({
    typeId: Number(chosen.get('type')) || null, useId: Number(chosen.get('use')) || null, me, forSomeoneElse, contractorsOn, set: setters,
  });
  const form = { ...typed, linkCandidates, registeredContractors };
  const surveyNotice = useSurveyNotice(form.propertyAddress, form.parcelId);
  const { selectedType, selectedUse, availableUses, isAnnualLicense, isReq } = useSelection(catalog, form.typeId, form.useId);
  const saveOrSubmit = useSaveApplication({ form, selectedUse, forSomeoneElse, fromQueue, showToast, onNavigate });
  // The email of the applicant's own account is a way to reply.
  const needsContact = Boolean(me) && !forSomeoneElse && !me?.email;
  const { headingRef, check, change } = useAnswerCheck({ form });
  const showProperty = !isAnnualLicense || PROPERTY_FIELDS.some(isReq);
  const labels = applicationLabels(isAnnualLicense);
  const fields = { form, isReq, labels, isAnnualLicense };
  const picksContractor = form.registeredContractors.length > 0 && !form.manualContractor;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!form.checking && !form.submitting) check();
  };

  return (
    <section ref={keepRef} id="section-permits-apply">
      {!form.checking && <ApplyIntro form={form} settings={catalog.settings} forSomeoneElse={forSomeoneElse} />}
      <ApplySteps form={form} isAnnualLicense={isAnnualLicense} documentsMissing={formMissingDocuments(form, selectedUse).length > 0} />

      {failed.map(({ what, meanwhile, error, asking, reload }) => (
        <LoadError key={what} what={what} message={error} busy={asking} onRetry={reload}>{meanwhile}</LoadError>
      ))}
      <div className="permit-apply-layout">
      <div className="card flush-bottom">
        {!form.correcting && !form.checking && <ProjectFinder catalog={catalog} form={form} />}
        <form onSubmit={handleSubmit}>
          {/* Hidden, not removed, while the answers are read: the page still knows what is unsaved. */}
          <div hidden={form.checking}>
          <div className="form-stack">
            <ApplicationSection section="permit" title="Permit">
              {form.correcting ? (
                <p className="flush">
                  <strong>{form.correctingName}</strong>
                  <span className="muted"> · To change the permit type, contact the city.</span>
                </p>
              ) : (
                <TypeAndUseSelects catalog={catalog} form={form} labels={labels} availableUses={availableUses} selectedType={selectedType} />
              )}
              <PermitNotices selectedType={selectedType} selectedUse={selectedUse} />
            </ApplicationSection>

            <ApplicationSection section="applicant" title="Applicant">
              <ApplicantFields {...fields} forSomeoneElse={forSomeoneElse} needsContact={needsContact} />
            </ApplicationSection>

            <ApplicationSection section="property" title="Property">
              <LocationFields {...fields} me={forSomeoneElse ? null : me} showParcel={showProperty} surveyNotice={surveyNotice} error={form.err} />
            </ApplicationSection>

            {showProperty && (
              <ApplicationSection section="owner" title="Owner and Contractor">
                <OwnerFields {...fields} defaultName={initialContact.name} />
                <ContractorSection {...fields} defaultName={initialContact.name} seqRef={contractorSeqRef} contractorsOn={contractorsOn} />
              </ApplicationSection>
            )}

            <ApplicationSection section="project" title="Project">
              <ProjectDetails {...fields} showValue={showProperty} selectedType={selectedType} error={form.err} />
            </ApplicationSection>

            <ApplicationSection section="documents" title="Supporting Documents">
              <SupportingDocuments form={form} selectedUse={selectedUse} />
            </ApplicationSection>

            <ApplicationSection section="certification" title="Certification">
              <label className="check">
                <input type="checkbox" name="accepted_terms" required checked={form.acceptedTerms} onChange={(e) => form.setAcceptedTerms(e.target.checked)} />
                <span>{certification(forSomeoneElse)}<RequiredMark /></span>
              </label>
            </ApplicationSection>

            {!form.checking && (
              <FormError
                error={form.err}
                fields={picksContractor ? { contractor_name: 'perm-contractor-select', contractor_license: 'perm-contractor-select' } : undefined}
              />
            )}
            <SubmitSection form={form} unavailable={selectedType?.comes_with_purchase} canSaveDraft={canSaveDraft(me, fromQueue)} onSaveDraft={() => saveOrSubmit(true)} />
          </div>
          </div>
          {form.checking && (
            <CheckAnswers
              headingRef={headingRef}
              sections={applicationAnswers(form, { labels, selectedType, selectedUse, showProperty, forSomeoneElse })}
              form={form}
              unavailable={selectedType?.comes_with_purchase}
              onChange={change}
              onSend={() => saveOrSubmit(false)}
            />
          )}
        </form>
      </div>

      <ApplicationSummary selectedType={selectedType} selectedUse={selectedUse} estimatedValue={form.estValue} fileCount={form.draftDocs.length + form.queuedDocs.length} />
      </div>
    </section>
  );
}
