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
import StatusBadge from '../../../core/StatusBadge.jsx';

const TERM = { fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.04em' };

function Fact({ term, strong = false, children }) {
  return (
    <div>
      <dt className="muted" style={TERM}>{term}</dt>
      <dd style={strong ? { margin: '.15rem 0 0', fontWeight: 600 } : { margin: '.15rem 0 0' }}>{children}</dd>
    </div>
  );
}

export default function PermitSummary({ permit, inspectionsEnabled }) {
  const inspections = permit.inspections || [];
  const balance = Number(permit.fee_summary?.balance_due_cents || 0);
  return (
    <aside className="card permit-summary-card" aria-label="Permit Summary" style={{ background: '#f8fafc', marginBottom: 0 }}>
      <h2 style={{ margin: '0 0 .75rem', fontSize: '1.02rem' }}>Permit Summary</h2>
      <dl style={{ margin: 0, display: 'grid', gap: '.6rem', fontSize: '.9rem' }}>
        <Fact term="Status"><StatusBadge status={permit.status} /></Fact>
        <Fact term="Applicant" strong>{permit.applicant_name || '—'}</Fact>
        <Fact term="Permit #" strong>{permit.permit_number || `#${permit.id}`}</Fact>
        {permit.parcel_id && <Fact term="Parcel">{permit.parcel_id}</Fact>}
        <div>
          <dt className="muted" style={TERM}>Fee Balance</dt>
          <dd style={{ margin: '.15rem 0 0', fontWeight: 700, color: balance > 0 ? '#b91c1c' : '#065f46' }}>
            ${(balance / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
          </dd>
        </div>
        {inspectionsEnabled && <Fact term="Inspections">{inspections.length} recorded</Fact>}
        {permit.requires_as_built && (
          <Fact term="As-Built Drawing">
            {permit.as_built_status && permit.as_built_status !== 'not_required'
              ? permit.as_built_status.replace('_', ' ')
              : 'Required at final'}
          </Fact>
        )}
      </dl>
    </aside>
  );
}
