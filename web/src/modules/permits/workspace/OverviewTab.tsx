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
import type { ComponentProps, ReactNode } from 'react';
import { api } from '../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import { useApi } from '../../../core/useApi.js';
import { useEditAddress } from '../../../core/useEditAddress.js';
import AiReviewSection from './AiReviewSection.jsx';
import ApplicantSummary from './ApplicantSummary.jsx';
import DetailsForm, { detailsOf } from './DetailsForm.jsx';
import LinkedPermits from './LinkedPermits.jsx';
import ReviewForm from './ReviewForm.jsx';
import SupplementalForm from './SupplementalForm.jsx';
import WatchersPanel from './WatchersPanel.jsx';
import type { CustomField, PermitDetail, RegisteredContractor, StaffUser } from '../detailTypes.js';
import type { ContractorCheckOut, PermitDetailOut } from '../../../core/apiTypes/index.js';

interface Details {
  permit: PermitDetail;
  within: string;
  isManager?: boolean;
  contractorsOn: boolean;
  registeredContractors: RegisteredContractor[];
  onUpdated: (permit: PermitDetail) => void;
}

/** The linked contractor's standing. It only adds a badge, so a failure is not told: the license itself is still shown. */
function useContractorCheck(permit: PermitDetail, contractorsOn: boolean) {
  const license = (permit.contractor_license || '').trim();
  const asked = permit.contractor_id
    ? `contractor_id=${encodeURIComponent(permit.contractor_id)}`
    : (license && `license=${encodeURIComponent(license)}`);
  return useApi<ContractorCheckOut>(asked && contractorsOn ? `/api/permits/contractors/check?${asked}` : null).data ?? null;
}

function ApplicantDetails({ permit, within, isManager, contractorsOn, registeredContractors, onUpdated }: Details) {
  const showToast = useToast();
  const contractorCheck = useContractorCheck(permit, contractorsOn);
  const [editingId, setEditingId] = useState<number | null>(null);
  const editing = isManager && editingId === permit.id;
  const close = () => setEditingId(null);
  useEditAddress('details', { rows: isManager ? [permit] : [], editingId: editing ? permit.id : null, open: () => setEditingId(permit.id), close });
  // Kept here, so that Back hides the form and keeps what was typed in it. Cancel drops it.
  const form = useAppForm({
    values: detailsOf(permit),
    record: permit.id,
    within,
    send: async (_, { changes, opened }) => {
      if (!Object.keys(changes).length) {
        close();
        return NOT_SENT;
      }
      const { contractor_id, ...changed } = changes;
      return api<PermitDetailOut>(`/api/permits/${permit.id}`, {
        method: 'PATCH',
        body: JSON.stringify(contractor_id === undefined ? changed : { ...changed, contractor_id: Number(contractor_id) }),
        opened,
      });
    },
    done: (updated) => {
      showToast(`Saved details for ${permit.permit_number}`, 'ok');
      close();
      onUpdated(updated);
    },
  });
  return (
    <div className="field-lg">
      <div className="head-row gap-below-sm">
        <h2 className="flush">
          {permit.permit_kind === 'annual_license' ? 'License & Applicant Details' : 'Property & Applicant'}
        </h2>
        {isManager && (
          <button
            type="button"
            className="btn sm nowrap"
            onClick={() => {
              if (editing) form.startOver();
              setEditingId(editing ? null : permit.id);
            }}
          >
            {editing ? 'Cancel' : 'Edit Details'}
          </button>
        )}
      </div>

      {editing
        ? <DetailsForm permit={permit} form={form} registeredContractors={registeredContractors} />
        : <ApplicantSummary permit={permit} isManager={isManager} contractorCheck={contractorCheck} onUpdated={onUpdated} />}
    </div>
  );
}

export default function OverviewTab({
  inspectionsEnabled, staffUsers, customFieldDefs, linkCandidates, outstandingTags, onAddReviewer, applicantStatus, ...details
}: Details & Pick<ComponentProps<typeof ReviewForm>, 'inspectionsEnabled' | 'outstandingTags' | 'onAddReviewer'> & {
  staffUsers: StaffUser[];
  customFieldDefs: CustomField[];
  linkCandidates: ComponentProps<typeof LinkedPermits>['linkCandidates'];
  applicantStatus: ReactNode;
}) {
  const { permit, within, isManager, onUpdated } = details;
  return (
    <div className="card">
      <div className="row align-top gap-below">
        <ApplicantDetails {...details} />
        <div className="field-lg">
          <h2>Review &amp; Fee Status</h2>
          {isManager ? (
            <>
              <ReviewForm
                permit={permit}
                within={within}
                inspectionsEnabled={inspectionsEnabled}
                outstandingTags={outstandingTags}
                onAddReviewer={onAddReviewer}
                onUpdated={onUpdated}
              />
              <WatchersPanel permit={permit} within={within} staffUsers={staffUsers} onUpdated={onUpdated} />
            </>
          ) : applicantStatus}
        </div>
      </div>

      {isManager && <AiReviewSection permit={permit} />}

      <SupplementalForm permit={permit} within={within} isManager={isManager} customFieldDefs={customFieldDefs} onUpdated={onUpdated} />

      <LinkedPermits permit={permit} within={within} linkCandidates={linkCandidates} onUpdated={onUpdated} />
    </div>
  );
}
