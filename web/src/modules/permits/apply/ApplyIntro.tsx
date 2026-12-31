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

import { projectValueProblem } from '../permitFees.js';
import type { PortalSettings } from '../detailTypes.js';
import type { Application, Draft } from './application.js';

const STEPS = ['Permit Type', 'Property & Details', 'Documents & Certification', 'Check & Submit'];

/** Which steps are done and where the applicant is, in words as well as colour. */
export function ApplySteps({ answers, checking, isAnnualLicense, documentsMissing }: {
  answers: Application; checking: boolean; isAnnualLicense: boolean; documentsMissing: boolean;
}) {
  const { permit_type_id, permit_use_id, property_address, project_description, estimated_value, accepted_terms } = answers;
  const done = checking ? [true, true, !documentsMissing] : [
    Boolean(permit_type_id && permit_use_id),
    Boolean((property_address.trim() || isAnnualLicense) && project_description.trim() && !projectValueProblem(estimated_value)),
    accepted_terms && !documentsMissing,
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
          {index === 2 && index !== current && documentsMissing && (checking || accepted_terms) && <span className="step-state">Documents missing</span>}
        </li>
      ))}
    </ol>
  );
}

export default function ApplyIntro({ draft, settings, forSomeoneElse }: {
  draft: Draft | null; settings?: Partial<PortalSettings>; forSomeoneElse: boolean;
}) {
  return (
    <>
      <div className="between gap-below">
        <h1 className="flush">
          {draft ? `${draft.correcting ? 'Correct Application' : 'Resume Draft'} ${draft.permit.permit_number || ''}` : 'Apply for a Permit'}
        </h1>
        <a href="/permits" target="_blank" rel="noreferrer" className="btn sm">View Public Permits Page<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      {draft?.correcting && (
        <section className="card box-warn" aria-label="What the city asked for">
          <strong>What the city asked for</strong>
          <p className="keep-lines flush">{draft.permit.review_notes || 'See the messages on this permit for details.'}</p>
        </section>
      )}

      {forSomeoneElse && (
        <div className="card box-info">
          <strong>Entering an application for someone else.</strong>{' '}
          Use the applicant&rsquo;s own name, email and phone. If they have an account with that verified email, the permit
          appears under their My Permits. If not, it appears once they create an account and verify the address.
        </div>
      )}

      {settings?.required_documents_note && (
        <div className="card surface">
          <h2 className="panel-title">Required Documents &amp; Instructions</h2>
          <p className="muted keep-lines flush">
            {settings.required_documents_note}
          </p>
        </div>
      )}
    </>
  );
}
