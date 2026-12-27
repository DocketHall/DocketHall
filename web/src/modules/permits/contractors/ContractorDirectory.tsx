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
import LoadError from '../../../core/LoadError.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import ContractorRow from './ContractorRow.jsx';
import type { Contractors } from './useContractors.js';
import WordOptions from '../../../core/WordOptions.jsx';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

export default function ContractorDirectory({ vm }: { vm: Contractors }) {
  const { items, filter, setFilter, loadError, reload, loading } = vm;
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 className="flush">Registered Contractors &amp; Businesses ({items.length})</h2>
        <div className="cluster">
          <label className="labelled-field">
            <span>Search license #, business, contact</span>
            <input maxLength={SEARCH_LENGTH} type="search" value={filter('q')} onChange={(e) => setFilter('q', e.target.value)} />
          </label>
          <label className="labelled-field">
            <span>Status Filter</span>
          <select value={filter('status')} onChange={(e) => setFilter('status', e.target.value)}>
            <option value="">All Statuses</option>
            <WordOptions kind="contractor_status" />
          </select>
          </label>
        </div>
      </div>

      {loadError ? (
        <LoadError message={loadError} onRetry={reload} />
      ) : loading ? (
        <p role="status" className="muted">Loading…</p>
      ) : items.length === 0 ? (
        <EmptyState>No contractor or business licenses match your filter.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Registered Contractors & Businesses" className="scroll-x">
        <DataTable aria-label="Registered Contractors & Businesses">
          <thead>
            <tr>
              <th scope="col">License # &amp; Business</th>
              <th scope="col">Type</th>
              <th scope="col">Credentials &amp; Expirations</th>
              <th scope="col">Compliance Gate</th>
              <th scope="col" className="col-actions">Actions</th>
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
