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
import BusyButton from '../BusyButton.jsx';
import DataTable from '../DataTable.jsx';
import LoadingSkeleton from '../LoadingSkeleton.jsx';
import Pagination from '../Pagination.jsx';
import BillRow from './BillRow.jsx';

export default function BillTable({ ledger, ledgerState, pg, rowActions }) {
  const { bills, loading, loadError, hasMore, loadingMore, statusFilter, q, loadBills, loadOlderBills } = ledgerState;
  if (loading) return <LoadingSkeleton variant="table" label="Loading bills…" />;
  if (loadError) {
    return (
      <div className="error-msg" role="alert">
        {loadError} <button type="button" className="btn sm" onClick={loadBills}>Try again</button>
      </div>
    );
  }
  if (bills.length === 0) {
    return (
      <p className="muted">{q.trim() || statusFilter ? 'Nothing matches these filters.' : `No ${ledger.noun === 'license or fee' ? 'license bills or fees' : `${ledger.noun}s`} yet.`}</p>
    );
  }
  return (
      <>
      <div role="region" aria-label="Bills and ledger" tabIndex={0} style={{ overflowX: 'auto' }}>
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
      />
      {hasMore && (
        <p style={{ margin: '.5rem 0 0' }}>
          Showing the newest {bills.length} bills.{' '}
          <BusyButton type="button" className="btn sm" busy={loadingMore} onClick={loadOlderBills}>
            {loadingMore ? 'Loading…' : 'Load older bills'}
          </BusyButton>
        </p>
      )}
      </>
  );
}
