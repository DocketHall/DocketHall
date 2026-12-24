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

import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import ContractorRow from './ContractorRow.jsx';

export default function ContractorDirectory({ vm }) {
  const { items, q, setQ, statusFilter, setStatusFilter, loadError, load, setLoadError, loaded } = vm;
  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <h2 style={{ margin: 0 }}>Registered Contractors &amp; Businesses ({items.length})</h2>
        <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
          <label className="labelled-field">
            <span>Search license #, business, contact</span>
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} style={{ minWidth: 220 }} />
          </label>
          <label className="labelled-field">
            <span>Status Filter</span>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All Statuses</option>
            <option value="active">Active</option>
            <option value="pending">Pending</option>
            <option value="suspended">Suspended</option>
            <option value="expired">Expired</option>
          </select>
          </label>
        </div>
      </div>

      {loadError ? (
        <div className="error-msg" role="alert">
          {loadError}{' '}
          <button type="button" className="btn sm" onClick={() => load().then(() => setLoadError('')).catch((e) => setLoadError(e.message))}>Try Again</button>
        </div>
      ) : !loaded ? (
        <p role="status" className="muted">Loading…</p>
      ) : items.length === 0 ? (
        <EmptyState>No contractor or business licenses match your filter.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Registered Contractors & Businesses" style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Registered Contractors & Businesses">
          <thead>
            <tr>
              <th scope="col">License # &amp; Business</th>
              <th scope="col">Type</th>
              <th scope="col">Credentials &amp; Expirations</th>
              <th scope="col">Compliance Gate</th>
              <th scope="col" style={{ width: 140 }}>Actions</th>
            </tr>
          </thead>
          <tbody>
              {items.map((c) => (
                <ContractorRow key={c.id} c={c} vm={vm} />
              ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
