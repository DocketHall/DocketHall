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


import React from 'react';
import AiReviewSection from './AiReviewSection.jsx';
import ApplicantStatus from './ApplicantStatus.jsx';
import ApplicantSummary from './ApplicantSummary.jsx';
import DetailsForm from './DetailsForm.jsx';
import LinkedPermits from './LinkedPermits.jsx';
import ReviewForm from './ReviewForm.jsx';
import SupplementalForm from './SupplementalForm.jsx';
import WatchersPanel from './WatchersPanel.jsx';
import type { ComponentProps, Dispatch, SetStateAction } from 'react';

type OverviewProps = ComponentProps<typeof AiReviewSection>
  & ComponentProps<typeof ApplicantStatus>
  & ComponentProps<typeof ApplicantSummary>
  & ComponentProps<typeof DetailsForm>
  & ComponentProps<typeof LinkedPermits>
  & ComponentProps<typeof ReviewForm>
  & ComponentProps<typeof SupplementalForm>
  & ComponentProps<typeof WatchersPanel>
  & { editingDetails: boolean; setEditingDetails: Dispatch<SetStateAction<boolean>> };

function ApplicantDetails(props: OverviewProps) {
  const { permit, isManager, detailsForm, editingDetails, setEditingDetails } = props;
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
              if (editingDetails) detailsForm.reset();
              setEditingDetails(v => !v);
            }}
          >
            {editingDetails ? 'Cancel' : 'Edit Details'}
          </button>
        )}
      </div>

      {editingDetails && isManager ? <DetailsForm {...props} /> : <ApplicantSummary {...props} />}
    </div>
  );
}

function ReviewStatus(props: OverviewProps) {
  return (
    <div className="field-lg">
      <h2>Review &amp; Fee Status</h2>
      {props.isManager ? (
        <>
          <ReviewForm {...props} />
          <WatchersPanel {...props} />
        </>
      ) : (
        <ApplicantStatus {...props} />
      )}
    </div>
  );
}

export default function OverviewTab(props: OverviewProps) {
  const { isManager, aiState, customForm, customFieldDefs } = props;
  const showAi = isManager && aiState.enabled && (aiState.checks?.completeness !== false || aiState.checks?.code_check !== false || aiState.reviews.length > 0);
  return (
    <div className="card" data-no-unsaved>{/* the workspace declares these */}
      <div className="row align-top gap-below">
        <ApplicantDetails {...props} />
        <ReviewStatus {...props} />
      </div>

      {showAi && <AiReviewSection {...props} />}

      {(customFieldDefs.length > 0 || Object.keys(customForm.form || {}).length > 0) && <SupplementalForm {...props} />}

      <LinkedPermits {...props} />
    </div>
  );
}
