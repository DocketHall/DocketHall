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

function progressClasses({ typeId, useId, propertyAddress, projectDesc, acceptedTerms }, isAnnualLicense) {
  const chosen = typeId && useId;
  const described = (propertyAddress.trim() || isAnnualLicense) && projectDesc.trim();
  return [
    chosen ? 'done' : 'active',
    described ? 'done' : (chosen ? 'active' : ''),
    acceptedTerms ? 'done' : (described ? 'active' : ''),
  ];
}

export default function ApplyIntro({ form, settings, forSomeoneElse, isAnnualLicense }) {
  const { correcting, draftId, draftNumber } = form;
  const [typeStep, detailStep, submitStep] = progressClasses(form, isAnnualLicense);
  return (
    <>
      <div className="between u-margin-bottom-1rem">
        <h1 className="u-margin-0">
          {correcting ? `Correct Application ${draftNumber}` : draftId ? `Resume Draft ${draftNumber}` : 'Apply for a Permit'}
        </h1>
        <a href="/permits" target="_blank" rel="noreferrer" className="btn sm">View Public Permits Page<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      {forSomeoneElse && (
        <div className="card u-background-blue-50 u-border-1px-solid-blue-200">
          <strong>Entering an application for someone else.</strong>{' '}
          Use the applicant&rsquo;s own name, email and phone. If they have an account with that verified email, the permit
          appears under their My Permits. If not, it appears once they create an account and verify the address.
        </div>
      )}

      {settings?.required_documents_note && (
        <div className="card u-background-slate-50">
          <h2 className="u-margin-bottom-0p45rem">Required Documents &amp; Instructions</h2>
          <pre className="u-margin-0 u-white-space-pre-wrap u-font-family-inherit u-font-size-0p9rem u-color-334e68">
            {settings.required_documents_note}
          </pre>
        </div>
      )}

      <ol className="step-pills" aria-label="Application progress">
        <li className={`step-pill ${typeStep}`}>1. Permit Type</li>
        <li className={`step-pill ${detailStep}`}>2. Property &amp; Details</li>
        <li className={`step-pill ${submitStep}`}>3. Documents &amp; Submit</li>
      </ol>
    </>
  );
}
