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

import React, { useMemo, useRef } from 'react';
import { useFeature } from '../../core/features.js';
import { hasPermission } from '../../core/api.js';
import { loadKnownContact } from '../../core/contactPrefill.js';
import { useToast } from '../../core/toast.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import ApplicantFields from './apply/ApplicantFields.jsx';
import ApplicationSummary from './apply/ApplicationSummary.jsx';
import ApplyIntro from './apply/ApplyIntro.jsx';
import ContractorSection from './apply/ContractorSection.jsx';
import LocationFields from './apply/LocationFields.jsx';
import OwnerFields from './apply/OwnerFields.jsx';
import { PermitNotices, TypeAndUseSelects } from './apply/PermitTypeFields.jsx';
import ProjectDetails from './apply/ProjectDetails.jsx';
import ProjectFinder from './apply/ProjectFinder.jsx';
import SubmitSection from './apply/SubmitSection.jsx';
import SupportingDocuments from './apply/SupportingDocuments.jsx';
import { useApplicationFields } from './apply/useApplicationFields.js';
import { useLoadApplication } from './apply/useLoadApplication.js';
import { useSaveApplication } from './apply/useSaveApplication.js';
import { useSurveyNotice } from './apply/useSurveyNotice.js';

/** The chosen type and use, and what the type requires. */
function useSelection(catalog, typeId, useId) {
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

  const selectedUse = useMemo(
    () => availableUses.find(u => String(u.id) === String(useId)) || null,
    [availableUses, useId],
  );
  return { selectedType, selectedUse, availableUses, isAnnualLicense, isReq };
}

// Parcel, owner and value: an annual license asks for them only when its type requires one.
const PROPERTY_FIELDS = ['parcel_id', 'owner_name', 'estimated_value', 'contractor_name', 'contractor_license'];

export default function PermitApplyPage({ initialTypeId = null, initialUseId = null, onNavigate, me = null }) {
  const keepRef = useKeepFocus();
  // Staff enter applications for other people, so nothing of their own is filled in.
  const forSomeoneElse = hasPermission(me, 'permits.manage');
  const initialContact = useMemo(
    () => (forSomeoneElse ? { name: '', email: '', phone: '' } : loadKnownContact(me)),
    [me, forSomeoneElse],
  );
  const { form, setters } = useApplicationFields(initialContact);
  const contractorsOn = useFeature('licensing', 'contractors');
  const contractorSeqRef = useRef(0);
  const showToast = useToast();
  const catalog = useLoadApplication({
    initialTypeId, initialUseId, me, forSomeoneElse, contractorsOn, set: setters, showToast,
  });
  const surveyNotice = useSurveyNotice(form.propertyAddress, form.parcelId);
  const { selectedType, selectedUse, availableUses, isAnnualLicense, isReq } = useSelection(catalog, form.typeId, form.useId);
  const saveOrSubmit = useSaveApplication({ form, selectedUse, forSomeoneElse, showToast, onNavigate });

  const handleSubmit = async (e) => {
    e.preventDefault();
    await saveOrSubmit(false);
  };

  return (
    <section ref={keepRef} id="section-permits-apply">
      <ApplyIntro form={form} settings={catalog.settings} forSomeoneElse={forSomeoneElse} isAnnualLicense={isAnnualLicense} />

      <div className="permit-apply-layout">
      <div className="card" style={{ overflow: 'visible', marginBottom: 0 }}>
        {!form.correcting && <ProjectFinder catalog={catalog} form={form} />}
        <form onSubmit={handleSubmit}>
          {form.correcting && (
            <p style={{ marginTop: 0 }}>
              <strong>{form.correctingName}</strong>
              <span className="muted"> · To change the permit type, contact the city.</span>
            </p>
          )}
          {!form.correcting && (
            <TypeAndUseSelects catalog={catalog} form={form} availableUses={availableUses} selectedType={selectedType} />
          )}

          <PermitNotices selectedType={selectedType} selectedUse={selectedUse} />

          <LocationFields form={form} isReq={isReq} isAnnualLicense={isAnnualLicense} surveyNotice={surveyNotice}>
            <ApplicantFields form={form} isReq={isReq} forSomeoneElse={forSomeoneElse} />
          </LocationFields>

          {(!isAnnualLicense || PROPERTY_FIELDS.some(isReq)) && (
            <>
              <OwnerFields form={form} isReq={isReq} defaultName={initialContact.name} />
              <ContractorSection
                form={form}
                isReq={isReq}
                defaultName={initialContact.name}
                seqRef={contractorSeqRef}
                contractorsOn={contractorsOn}
              />
            </>
          )}

          <ProjectDetails form={form} isReq={isReq} isAnnualLicense={isAnnualLicense} selectedType={selectedType} />

          <SupportingDocuments queuedDocs={form.queuedDocs} setQueuedDocs={form.setQueuedDocs} />

          <SubmitSection
            form={form}
            forSomeoneElse={forSomeoneElse}
            unavailable={selectedType?.comes_with_purchase}
            onSaveDraft={() => saveOrSubmit(true)}
          />
        </form>
      </div>

      <ApplicationSummary selectedType={selectedType} selectedUse={selectedUse} queuedDocs={form.queuedDocs} />
      </div>
    </section>
  );
}
