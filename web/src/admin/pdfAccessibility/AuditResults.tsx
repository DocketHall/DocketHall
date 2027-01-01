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
import AuditRow from './AuditRow.jsx';
import { keyOf } from './triage.js';
import type { RowActions } from './AuditRow.jsx';
import type { AuditItem } from './types.js';
import type { BulkSorting } from './useBulkTriage.js';
import type { Repairs } from './useRepair.js';

interface AuditResultsProps extends RowActions {
  items: AuditItem[];
  bulk: BulkSorting;
  repairs: Repairs;
}

export default function AuditResults({ items, bulk, repairs, ...rowActions }: AuditResultsProps) {
  return (
    <div role="region" aria-label="PDF accessibility audit results" tabIndex={0} className="scroll-x">
      <table aria-label="PDF accessibility audit results" className="table responsive-cards">
        <thead>
          <tr>
            <th scope="col">Select</th>
            <th scope="col">Document</th>
            <th scope="col">Module</th>
            <th scope="col">Triage</th>
            <th scope="col">Automatic checks</th>
            <th scope="col">Findings</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          {items.map((it) => (
            <AuditRow
              key={keyOf(it)}
              it={it}
              selected={bulk.selected.includes(keyOf(it))}
              onSelect={bulk.toggle}
              sortedTogether={bulk.rounds}
              repairing={repairs.busyKey === keyOf(it)}
              onRepair={repairs.repair}
              {...rowActions}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}
