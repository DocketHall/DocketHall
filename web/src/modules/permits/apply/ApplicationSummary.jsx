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
import { applicationFeeText } from '../permitFees.js';

export default function ApplicationSummary({ selectedType, selectedUse, queuedDocs }) {
  return (
    <aside className="card permit-summary-card u-background-slate-50 u-margin-bottom-0" aria-label="Application Summary">
      <h2 className="u-margin-0-0-0p75rem u-font-size-1p02rem">Application Summary</h2>
      <dl className="u-margin-0 u-display-grid u-gap-0p6rem u-font-size-0p9rem">
        <div>
          <dt className="muted u-font-size-0p78rem u-text-transform-uppercase u-letter-spacing-0p04em">Permit Category</dt>
          <dd className="u-margin-0p15rem-0-0 u-font-weight-600">{selectedType?.name || 'Select a permit type'}</dd>
        </div>
        <div>
          <dt className="muted u-font-size-0p78rem u-text-transform-uppercase u-letter-spacing-0p04em">Application / Use</dt>
          <dd className="u-margin-0p15rem-0-0 u-font-weight-600">{selectedUse?.name || 'Select a use'}</dd>
        </div>
        <div>
          <dt className="muted u-font-size-0p78rem u-text-transform-uppercase u-letter-spacing-0p04em">Fee Schedule</dt>
          <dd className="u-margin-0p15rem-0-0 u-font-weight-600 u-color-primary">
            {applicationFeeText(selectedType, selectedUse)}
          </dd>
        </div>
        <div>
          <dt className="muted u-font-size-0p78rem u-text-transform-uppercase u-letter-spacing-0p04em">Attachments</dt>
          <dd className="u-margin-0p2rem-0-0">
            {selectedUse && (selectedUse.requires_plans || selectedUse.requires_coi || selectedUse.requires_survey) ? (
              <ul className="u-margin-0 u-padding-left-1p15rem u-display-grid u-gap-0p2rem">
                {selectedUse.requires_plans && <li>Design Plans</li>}
                {selectedUse.requires_coi && <li>Certificate of Insurance</li>}
                {selectedUse.requires_survey && <li>Land Survey / Photos</li>}
              </ul>
            ) : (
              <span className="muted">Optional supporting documents</span>
            )}
            <div className="muted u-font-size-0p82rem u-margin-top-0p35rem">
              {queuedDocs.length} {queuedDocs.length === 1 ? 'file' : 'files'} attached
            </div>
          </dd>
        </div>
      </dl>
    </aside>
  );
}
