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
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import LoadError from '../../../core/LoadError.jsx';
import SubmissionRow from './SubmissionRow.jsx';

export default function ProposalsCard({ submissions, subsErr, agendas, categories, loadAll, loadSubs, onNavigate }) {
  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem' }}>
          <h2 style={{ margin: 0 }}>Council &amp; Staff Proposals</h2>
          <span className="badge draft">{submissions.length} pending</span>
        </div>
        <button type="button" className="btn sm" onClick={() => onNavigate('#council')}>
          + Submit Proposal
        </button>
      </div>
      {subsErr ? (
        <LoadError message={subsErr} onRetry={loadSubs} />
      ) : submissions.length === 0 ? (
        <EmptyState>No pending council or staff proposals.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Council & Staff Proposals" style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Council & Staff Proposals">
          <thead>
            <tr><th scope="col">Submitted Item</th><th scope="col">From</th><th scope="col">Requested</th><th scope="col">Assign to Agenda</th><th scope="col">Actions</th></tr>
          </thead>
          <tbody>
            {submissions.map(s => (
              <SubmissionRow key={s.id} sub={s} agendas={agendas} categories={categories} onReloadAll={loadAll} onReloadSubs={loadSubs} />
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
