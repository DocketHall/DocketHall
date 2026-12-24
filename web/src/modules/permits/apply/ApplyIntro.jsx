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

const STEPS = ['Permit Type', 'Property & Details', 'Documents & Certification', 'Check & Submit'];

/** Which steps are done and where the applicant is, in words as well as colour. */
export function ApplySteps({ form, isAnnualLicense }) {
  const { typeId, useId, propertyAddress, projectDesc, acceptedTerms, checking } = form;
  const done = checking ? [true, true, true] : [
    Boolean(typeId && useId),
    Boolean((propertyAddress.trim() || isAnnualLicense) && projectDesc.trim()),
    acceptedTerms,
  ];
  const firstOpen = done.indexOf(false);
  const current = checking ? 3 : firstOpen === -1 ? 2 : firstOpen;
  return (
    <ol className="step-pills" aria-label="Application progress">
      {STEPS.map((step, index) => (
        <li
          key={step}
          className={`step-pill ${index === current ? 'active' : done[index] ? 'done' : ''}`}
          aria-current={index === current ? 'step' : undefined}
        >
          {index + 1}. {step}
          {index === current && <span className="step-state">Current step</span>}
          {index !== current && done[index] && <span className="step-state">Done</span>}
        </li>
      ))}
    </ol>
  );
}

export default function ApplyIntro({ form, settings, forSomeoneElse }) {
  const { correcting, draftId, draftNumber } = form;
  return (
    <>
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>
          {correcting ? `Correct Application ${draftNumber}` : draftId ? `Resume Draft ${draftNumber}` : 'Apply for a Permit'}
        </h1>
        <a href="/permits" target="_blank" rel="noreferrer" className="btn sm">View Public Permits Page<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      {forSomeoneElse && (
        <div className="card" style={{ background: 'var(--cd-blue-50)', border: '1px solid var(--cd-blue-200)' }}>
          <strong>Entering an application for someone else.</strong>{' '}
          Use the applicant&rsquo;s own name, email and phone. If they have an account with that verified email, the permit
          appears under their My Permits. If not, it appears once they create an account and verify the address.
        </div>
      )}

      {settings?.required_documents_note && (
        <div className="card" style={{ background: 'var(--cd-slate-50)' }}>
          <h2 style={{ marginBottom: '.45rem' }}>Required Documents &amp; Instructions</h2>
          <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: '.9rem', color: 'var(--cd-steel)' }}>
            {settings.required_documents_note}
          </pre>
        </div>
      )}
    </>
  );
}
