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
import { documentChecklist } from './missingDocuments.js';

export default function ApplicationSummary({ selectedType, selectedUse, queuedDocs }) {
  return (
    <aside className="card permit-summary-card" aria-label="Application Summary">
      <h2>Application Summary</h2>
      <dl className="list-grid small-text flush-top flush-bottom">
        <div>
          <dt className="muted prm-term">Permit Category</dt>
          <dd className="gap-above-sm flush-bottom strong">{selectedType?.name || 'Select a permit type'}</dd>
        </div>
        <div>
          <dt className="muted prm-term">Application / Use</dt>
          <dd className="gap-above-sm flush-bottom strong">{selectedUse?.name || 'Select a use'}</dd>
        </div>
        <div>
          <dt className="muted prm-term">Fee Schedule</dt>
          <dd className="gap-above-sm flush-bottom strong text-accent">
            {applicationFeeText(selectedType, selectedUse)}
          </dd>
        </div>
        <div>
          <dt className="muted prm-term">Attachments</dt>
          <dd className="gap-above-sm flush-bottom">
            {documentChecklist(selectedUse).length > 0 ? (
              <ul className="list-grid sublist">
                {documentChecklist(selectedUse).map((d) => <li key={d.name}>{d.name}{!d.required && ' (optional)'}</li>)}
              </ul>
            ) : (
              <span className="muted">Optional supporting documents</span>
            )}
            <div className="muted help-text">
              {queuedDocs.length} {queuedDocs.length === 1 ? 'file' : 'files'} attached
            </div>
          </dd>
        </div>
      </dl>
    </aside>
  );
}
