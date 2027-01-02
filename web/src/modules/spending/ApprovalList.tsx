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

import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { formatDateOnly } from '../../core/format.js';
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { LoadMore } from '../../core/LoadMore.jsx';
import type { LoadedPages } from '../../core/loaded.js';
import type { SpendingApprovalOut } from '../../core/apiTypes/index.js';
import { limitWords } from './limitWords.js';
import ApprovalBadges from './ApprovalBadges.jsx';

export default function ApprovalList({ list, empty, onOpen }: { list: LoadedPages<SpendingApprovalOut>; empty: string; onOpen: (id: number) => void }) {
  if (list.error) return <LoadError message={list.error} onRetry={list.reload} />;
  if (list.loading) return <LoadingSkeleton variant="table" label="Loading approvals…" />;
  if (!list.items.length) return <EmptyState>{empty}</EmptyState>;
  return (
    <div className="card">
      <div className="scroll-x" role="region" aria-label="Spending approvals (scrollable)" tabIndex={0}>
        <DataTable aria-label="Spending approvals">
          <thead>
            <tr>
              <th scope="col">Purpose</th>
              <th scope="col">Vendor</th>
              <th scope="col">Approved</th>
              <th scope="col">Limit</th>
              <th scope="col">Spent</th>
              <th scope="col">Left</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {list.items.map((approval) => (
              <tr key={approval.id}>
                <td><button type="button" className="link-btn" onClick={() => onOpen(approval.id)}>{approval.purpose}</button>{approval.code && <div className="muted small-text">{approval.code}</div>}</td>
                <td>{approval.vendor}</td>
                <td className="nowrap">{formatDateOnly(approval.approved_on)}</td>
                <td>{limitWords(approval)}</td>
                <td>{approval.spent}{approval.percent !== null && ` (${approval.percent}%)`}</td>
                <td>{approval.left || '—'}</td>
                <td><ApprovalBadges approval={approval} /></td>
              </tr>
            ))}
          </tbody>
        </DataTable>
      </div>
      <LoadMore list={list} noun="approvals" />
    </div>
  );
}
