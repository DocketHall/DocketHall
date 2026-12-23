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
    <aside className="card permit-summary-card" aria-label="Application Summary" style={{ background: 'var(--cd-slate-50)', marginBottom: 0 }}>
      <h2 style={{ margin: '0 0 .75rem', fontSize: '1.02rem' }}>Application Summary</h2>
      <dl style={{ margin: 0, display: 'grid', gap: '.6rem', fontSize: '.9rem' }}>
        <div>
          <dt className="muted" style={{ fontSize: '.78rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Permit Category</dt>
          <dd style={{ margin: '.15rem 0 0', fontWeight: 600 }}>{selectedType?.name || 'Select a permit type'}</dd>
        </div>
        <div>
          <dt className="muted" style={{ fontSize: '.78rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Application / Use</dt>
          <dd style={{ margin: '.15rem 0 0', fontWeight: 600 }}>{selectedUse?.name || 'Select a use'}</dd>
        </div>
        <div>
          <dt className="muted" style={{ fontSize: '.78rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Fee Schedule</dt>
          <dd style={{ margin: '.15rem 0 0', fontWeight: 600, color: 'var(--cd-primary)' }}>
            {applicationFeeText(selectedType, selectedUse)}
          </dd>
        </div>
        <div>
          <dt className="muted" style={{ fontSize: '.78rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Attachments</dt>
          <dd style={{ margin: '.2rem 0 0' }}>
            {selectedUse && (selectedUse.requires_plans || selectedUse.requires_coi || selectedUse.requires_survey) ? (
              <ul style={{ margin: 0, paddingLeft: '1.15rem', display: 'grid', gap: '.2rem' }}>
                {selectedUse.requires_plans && <li>Design Plans</li>}
                {selectedUse.requires_coi && <li>Certificate of Insurance</li>}
                {selectedUse.requires_survey && <li>Land Survey / Photos</li>}
              </ul>
            ) : (
              <span className="muted">Optional supporting documents</span>
            )}
            <div className="muted" style={{ fontSize: '.82rem', marginTop: '.35rem' }}>
              {queuedDocs.length} {queuedDocs.length === 1 ? 'file' : 'files'} attached
            </div>
          </dd>
        </div>
      </dl>
    </aside>
  );
}
