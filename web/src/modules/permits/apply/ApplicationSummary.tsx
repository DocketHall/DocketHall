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
import { usePriceForValue } from './usePriceForValue.js';
import { documentChecklist } from './missingDocuments.js';
import type { PermitType, PermitUse } from '../detailTypes.js';
import { counted } from '../../../core/words.js';

export default function ApplicationSummary({ selectedType, selectedUse, estimatedValue, fileCount }: {
  selectedType?: PermitType | null; selectedUse?: PermitUse | null;
  estimatedValue: string;
  /** Files already on the saved application and those waiting to be sent. */
  fileCount: number;
}) {
  const priced = usePriceForValue(selectedType, selectedUse, estimatedValue);
  return (
    <aside className="card permit-summary-card" aria-label="Application Summary">
      <h2>Application Summary</h2>
      <dl className="list-grid small-text flush-top flush-bottom">
        <div>
          <dt className="kicker">Permit Category</dt>
          <dd className="flush gap-above-sm strong">{selectedType?.name || 'Select a permit type'}</dd>
        </div>
        <div>
          <dt className="kicker">Application / Use</dt>
          <dd className="flush gap-above-sm strong">{selectedUse?.name || 'Select a use'}</dd>
        </div>
        <div>
          <dt className="kicker">Fee Schedule</dt>
          <dd className="flush gap-above-sm strong text-accent">
            {priced || applicationFeeText(selectedType, selectedUse)}
          </dd>
        </div>
        <div>
          <dt className="kicker">Attachments</dt>
          <dd className="flush gap-above-sm">
            {documentChecklist(selectedUse).length > 0 ? (
              <ul className="list-grid sublist">
                {documentChecklist(selectedUse).map((d) => <li key={d.name}>{d.name}{!d.required && ' (optional)'}</li>)}
              </ul>
            ) : (
              <span className="muted">Optional supporting documents</span>
            )}
            <div className="muted help-text">
              {counted(fileCount, 'file')} attached
            </div>
          </dd>
        </div>
      </dl>
    </aside>
  );
}
