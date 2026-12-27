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
import type { ContractorRegistration } from './types.js';
import { inWords } from '../../core/words.js';

/** The heading of a contractor's registration, with where it stands and what is missing. */
export default function ContractorRegistrationStatus({ contractor }: { contractor?: ContractorRegistration | null }) {
  return (
    <>
      <div className="between wraps-head">
        <div>
          <h2 className="flush">My Contractor Registration</h2>
          <p className="muted subtitle">
            {contractor
              ? 'Keep your city contractor registration, license expiration, and Certificate of Insurance up to date.'
              : 'Register your contracting business once so applicants can select you on permits. Submit this form first. Then you can upload your Certificate of Insurance (COI) on this page.'}
          </p>
        </div>
        {contractor && (
          <span className={`badge ${contractor.status === 'active' ? 'active' : contractor.status === 'pending' ? 'draft' : 'disabled'}`}>
            {inWords('contractor_status', contractor.status)}
          </span>
        )}
      </div>

      {contractor && contractor.status === 'pending' && (
        <div className="box-warn box-pad-sm gap-below text-warn">
          Your registration or compliance update is pending staff review.
          {!contractor.coi_on_file && ' Next, select Upload COI below and send your Certificate of Insurance.'}
        </div>
      )}

      {contractor && contractor.compliance_issues && contractor.compliance_issues.length > 0 && (
        <div role="alert" className="box-error box-pad-sm gap-below text-error">
          <strong>Compliance Notice:</strong> {contractor.compliance_issues.join('; ')}
        </div>
      )}
    </>
  );
}
