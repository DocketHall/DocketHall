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
import { formatCents } from '../../../core/money.js';
import StatusBadge from '../../../core/StatusBadge.jsx';
import type { ReactNode } from 'react';
import type { PermitDetail } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';

function Fact({ term, strong = false, children }: { term: string; strong?: boolean; children?: ReactNode }) {
  return (
    <div>
      <dt className="kicker">{term}</dt>
      <dd className={strong ? 'flush strong' : 'flush'}>{children}</dd>
    </div>
  );
}

export default function PermitSummary({ permit, inspectionsEnabled }: { permit: PermitDetail; inspectionsEnabled?: boolean }) {
  const inspections = permit.inspections || [];
  const balance = Number(permit.fee_summary?.balance_due_cents || 0);
  return (
    <aside className="card permit-summary-card" aria-label="Permit Summary">
      <h2>Permit Summary</h2>
      <dl className="list-grid flush">
        <Fact term="Status"><StatusBadge kind="permit_status" status={permit.status} /></Fact>
        <Fact term="Applicant" strong>{permit.applicant_name || '—'}</Fact>
        <Fact term="Permit #" strong>{permit.permit_number || `#${permit.id}`}</Fact>
        {permit.parcel_id && <Fact term="Parcel">{permit.parcel_id}</Fact>}
        <div>
          <dt className="kicker">Fee Balance</dt>
          <dd className={balance > 0 ? 'flush strong text-error' : 'flush strong text-success'}>
            {formatCents(balance)}
          </dd>
        </div>
        {inspectionsEnabled && <Fact term="Inspections">{inspections.length} recorded</Fact>}
        {permit.requires_as_built && (
          <Fact term="As-Built Drawing">
            {permit.as_built_status && permit.as_built_status !== 'not_required'
              ? inWords('as_built_status', permit.as_built_status)
              : 'Required at final'}
          </Fact>
        )}
      </dl>
    </aside>
  );
}
