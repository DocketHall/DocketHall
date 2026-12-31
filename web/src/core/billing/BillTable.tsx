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
import type { ComponentProps } from 'react';
import type { Ledger } from '../componentTypes.js';
import type { BillPages } from '../componentTypes.js';
import DataTable from '../DataTable.jsx';
import LoadingSkeleton from '../LoadingSkeleton.jsx';
import Pagination from '../Pagination.jsx';
import type { Bills } from './useBills.js';
import BillRow from './BillRow.jsx';
import LoadError from '../LoadError.jsx';

interface BillTableProps {
  ledger: Ledger;
  bills: Bills;
  isFiltered: boolean;
  pg: BillPages;
  rowActions: Omit<ComponentProps<typeof BillRow>, 'bill'>;
}

export default function BillTable({ ledger, bills, isFiltered, pg, rowActions }: BillTableProps) {
  if (bills.loading) return <LoadingSkeleton variant="table" label="Loading bills…" />;
  if (bills.error) {
    return (
      <LoadError message={bills.error} onRetry={bills.reload} />
    );
  }
  if (bills.items.length === 0) {
    return (
      <p className="muted">{isFiltered ? 'Nothing matches these filters.' : `No ${ledger.noun === 'license or fee' ? 'license bills or fees' : `${ledger.noun}s`} yet.`}</p>
    );
  }
  return (
      <>
      <div role="region" aria-label="Bills and ledger" tabIndex={0} className="scroll-x">
        <DataTable aria-label="Bills and ledger">
          <thead>
            <tr>
              <th scope="col">Reference #</th>
              <th scope="col">Type / Account</th>
              <th scope="col">Payer &amp; Address</th>
              <th scope="col">Description</th>
              <th scope="col">Amount</th>
              <th scope="col">Due</th>
              <th scope="col">Status</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {pg.pageItems.map(b => <BillRow key={b.id} bill={b} {...rowActions} />)}
          </tbody>
        </DataTable>
      </div>
      <Pagination
        page={pg.page}
        totalPages={pg.totalPages}
        totalItems={pg.totalItems}
        pageSize={pg.pageSize}
        onPageChange={pg.setPage}
        onPageSizeChange={pg.setPageSize}
        more={{ hasMore: bills.hasMore, loading: bills.asking, loadMore: bills.loadMore, error: bills.moreError }}
      />
      </>
  );
}
