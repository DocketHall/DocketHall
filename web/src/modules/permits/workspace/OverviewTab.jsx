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

function ApplicantDetails(props) {
  const { permit, isManager, detailsForm, editingDetails, setEditingDetails } = props;
  return (
    <div style={{ flex: 1, minWidth: '240px' }}>
      <div className="between" style={{ marginBottom: '.4rem' }}>
        <h2 style={{ margin: 0, fontSize: '.95rem' }}>
          {permit.permit_kind === 'annual_license' ? 'License & Applicant Details' : 'Property & Applicant'}
        </h2>
        {isManager && (
          <button
            type="button"
            className="btn sm"
            onClick={() => {
              detailsForm.reset();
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

function ReviewStatus(props) {
  return (
    <div style={{ flex: 1, minWidth: '260px' }}>
      <h2 style={{ margin: '0 0 .4rem', fontSize: '.95rem' }}>Review &amp; Fee Status</h2>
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

export default function OverviewTab(props) {
  const { isManager, aiState, customForm, customFieldDefs } = props;
  const showAi = isManager && aiState.enabled && (aiState.checks?.completeness !== false || aiState.checks?.code_check !== false || aiState.reviews.length > 0);
  return (
    <div className="card">
      <div className="row" style={{ marginBottom: '.85rem', alignItems: 'flex-start' }}>
        <ApplicantDetails {...props} />
        <ReviewStatus {...props} />
      </div>

      {showAi && <AiReviewSection {...props} />}

      {(customFieldDefs.length > 0 || Object.keys(customForm.form || {}).length > 0) && <SupplementalForm {...props} />}

      <LinkedPermits {...props} />
    </div>
  );
}
