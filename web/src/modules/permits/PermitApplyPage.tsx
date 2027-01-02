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
import { useMemo, useState, type FormEvent } from 'react';
import LoadError from '../../core/LoadError.jsx';
import { useFeature } from '../../core/features.js';
import { hasPermission } from '../../core/api.js';
import { loadKnownContact } from '../../core/contactPrefill.js';
import FormError from '../../core/FormError.jsx';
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
import { askedOfApplicant, missingDocuments } from './apply/missingDocuments.js';
import { useAnswerCheck } from './apply/useAnswerCheck.js';
import { useAnswers } from './apply/application.js';
import { withOwnDetails } from './apply/ownDetails.js';
import { useApplicationForm } from './apply/useApplicationForm.js';
import { useContractorCheck } from './apply/useContractorCheck.js';
import { useApplicationLists, useOwnDetails, useOwnerOfAddress, useStartingAnswers } from './apply/useLoadApplication.js';
import { useSurveyNotice } from './apply/useSurveyNotice.js';
import type { Application, Draft, QueuedDoc } from './apply/application.js';
import type { ContractorCheck } from './detailTypes.js';
import type { UserPayload } from '../../core/types.js';
import type { CatalogType, CatalogUse } from './types.js';

/** The chosen type and use, and what the type requires. */
function useSelection(
  catalog: { types?: CatalogType[]; uses?: CatalogUse[] },
  { permit_type_id: typeId, permit_use_id: useId, performed_by: performedBy }: Application,
) {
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
    () => askedOfApplicant(availableUses.find(u => String(u.id) === String(useId)) || null, isAnnualLicense, performedBy),
    [availableUses, useId, isAnnualLicense, performedBy],
  );
  const contractorInsures = !isAnnualLicense && Boolean(selectedUse?.requires_coi);
  return { selectedType, selectedUse, availableUses, isAnnualLicense, isReq, contractorInsures };
}

const namedBy = (link: URLSearchParams) => ({ typeId: Number(link.get('type')) || null, useId: Number(link.get('use')) || null });

/** The files on the application, saved and chosen, and the required ones that it still lacks. */
function attachments(draft: Draft | null, files: QueuedDoc[], check: ContractorCheck | null, use: CatalogUse | null) {
  const uploaded = draft?.documents || [];
  const attached = [...uploaded, ...files];
  const contractorInsured = Boolean(check?.contractor?.coi_on_file);
  return {
    uploaded, attached, contractorInsured,
    missing: missingDocuments(use, attached.map((d) => d.category), contractorInsured, attached.map((d) => d.item)),
  };
}

// Where a contractor is picked from the city's list, the list is what to correct.
const PICKER_FIELDS = { contractor_name: 'perm-contractor-select', contractor_license: 'perm-contractor-select' };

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
  const [link] = useSearchParams();
  // Staff enter applications for other people, so nothing of their own is filled in.
  const forSomeoneElse = hasPermission(me, 'permits.manage');
  const initialContact = useMemo(
    () => (forSomeoneElse ? { name: '', email: '', phone: '' } : loadKnownContact(me)),
    [me, forSomeoneElse],
  );
  const contractorsOn = useFeature('permits', 'contractors');
  const { catalog, linkCandidates, registeredContractors, failed } = useApplicationLists(contractorsOn);
  const { start, setStart, draft, setDraft, failed: draftFailed } = useStartingAnswers({
    contact: initialContact, catalog, ...namedBy(link),
  });
  const [checking, setChecking] = useState(false); // the answers are shown before they are sent
  const complete = (values: Application) => withOwnDetails(values, { draft, catalog, contact: initialContact });
  const { form, save } = useApplicationForm({ start, setStart, draft, setDraft, forSomeoneElse, fromQueue, setChecking, onNavigate, complete });
  const { attach, register, busy, error } = form;
  useOwnDetails({ form, me, wanted: !forSomeoneElse, contractorsOn, setStart });

  const answers = complete(useAnswers(form));
  const surveyNotice = useSurveyNotice(answers.property_address, answers.parcel_id);
  const { contractorCheck, checkLicense } = useContractorCheck(answers, contractorsOn);
  const { selectedType, selectedUse, availableUses, isAnnualLicense, isReq, contractorInsures } = useSelection(catalog, answers);
  const { headingRef, check, change } = useAnswerCheck(form, checking, setChecking, contractorInsures);
  // The email of the applicant's own account is a way to reply.
  const needsContact = Boolean(me) && !forSomeoneElse && !me?.email;
  const showProperty = !isAnnualLicense || PROPERTY_FIELDS.some(isReq);
  useOwnerOfAddress({ form, me, draft, asked: showProperty, name: initialContact.name, address: answers.property_address });
  const labels = applicationLabels(isAnnualLicense);
  const fields = { form, answers, isReq, labels, isAnnualLicense };
  const correcting = Boolean(draft?.correcting);
  const { uploaded, attached, contractorInsured, missing } = attachments(draft, answers.files, contractorCheck, selectedUse);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!checking && !busy) check();
  };

  return (
    <section ref={keepRef} id="section-permits-apply">
      {!checking && <ApplyIntro draft={draft} settings={catalog.settings} forSomeoneElse={forSomeoneElse} />}
      <ApplySteps answers={answers} checking={checking} isAnnualLicense={isAnnualLicense} documentsMissing={missing.length > 0} />

      {[...draftFailed, ...failed].map(({ what, meanwhile, error: message, asking, reload }) => (
        <LoadError key={what} what={what} message={message} busy={asking} onRetry={reload}>{meanwhile}</LoadError>
      ))}
      <div className="permit-apply-layout">
      <div className="card flush-bottom">
        {!correcting && <div hidden={checking}><ProjectFinder catalog={catalog} form={form} useId={answers.permit_use_id} /></div>}
        {/* Not a <Form>: what this sends to is the page that shows the answers, and an error is told beside the buttons. */}
        {/* eslint-disable-next-line no-restricted-syntax -- see above */}
        <form ref={attach} onSubmit={handleSubmit}>
          {/* Hidden, not removed, while the answers are read: the page still knows what is unsaved. */}
          <div hidden={checking}>
          <div className="form-stack">
            <ApplicationSection section="permit" title="Permit">
              {correcting ? (
                <p className="flush">
                  <strong>{draft?.permit.permit_type_name}: {draft?.permit.permit_use_name}</strong>
                  <span className="muted"> · To change the permit type, contact the city.</span>
                </p>
              ) : (
                <TypeAndUseSelects catalog={catalog} form={form} answers={answers} labels={labels} availableUses={availableUses} />
              )}
              <PermitNotices selectedType={selectedType} selectedUse={selectedUse} />
            </ApplicationSection>

            <ApplicationSection section="applicant" title="Applicant">
              <ApplicantFields form={form} isReq={isReq} labels={labels} forSomeoneElse={forSomeoneElse} needsContact={needsContact} />
            </ApplicationSection>

            <ApplicationSection section="property" title="Property">
              <LocationFields {...fields} me={forSomeoneElse ? null : me} showParcel={showProperty} surveyNotice={surveyNotice} />
            </ApplicationSection>

            {showProperty && (
              <ApplicationSection section="owner" title="Owner and Contractor">
                <OwnerFields form={form} answers={answers} isReq={isReq} labels={labels} defaultName={initialContact.name} />
                <ContractorSection
                  form={form}
                  answers={answers}
                  isReq={isReq}
                  labels={labels}
                  defaultName={initialContact.name}
                  registeredContractors={registeredContractors}
                  contractorCheck={contractorCheck}
                  onLicenseLeft={checkLicense}
                />
              </ApplicationSection>
            )}

            <ApplicationSection section="project" title="Project">
              <ProjectDetails {...fields} showValue={showProperty} selectedType={selectedType} selectedUse={selectedUse} draft={draft} linkCandidates={linkCandidates} />
            </ApplicationSection>

            <ApplicationSection section="documents" title="Supporting Documents">
              <SupportingDocuments form={form} files={answers.files} uploaded={uploaded} contractorInsured={contractorInsured} selectedUse={selectedUse} />
            </ApplicationSection>

            <ApplicationSection section="certification" title="Certification">
              <label className="check">
                <input type="checkbox" required {...register('accepted_terms')} />
                <span>{certification(forSomeoneElse)}<RequiredMark /></span>
              </label>
            </ApplicationSection>

            {!checking && (
              <FormError
                error={error}
                fields={registeredContractors.length > 0 && !answers.manual_contractor ? PICKER_FIELDS : undefined}
              />
            )}
            <SubmitSection busy={busy} correcting={correcting} unavailable={selectedType?.comes_with_purchase} canSaveDraft={canSaveDraft(me, fromQueue)} onSaveDraft={() => save(true)} />
          </div>
          </div>
          {checking && (
            <CheckAnswers
              headingRef={headingRef}
              sections={applicationAnswers(answers, { labels, selectedType, selectedUse, showProperty, forSomeoneElse, draft, linkCandidates })}
              error={error}
              busy={busy}
              correcting={correcting}
              unavailable={selectedType?.comes_with_purchase}
              onChange={change}
              onSend={() => save(false, missing)}
            />
          )}
        </form>
      </div>

      <ApplicationSummary selectedType={selectedType} selectedUse={selectedUse} estimatedValue={answers.estimated_value} fileCount={attached.length} />
      </div>
    </section>
  );
}
