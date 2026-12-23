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
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import Pagination from '../../core/Pagination.jsx';
import ReservationRow from './ReservationRow.jsx';

export default function ReservationsPanel({
  reservations, reservationsPg, statusFilter, changeStatusFilter, loading, loadError,
  busyResId, patchReservation, setEditingRes, loadAll,
}) {
  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.75rem' }}>
        <h2 style={{ margin: 0 }}>Reservation Requests</h2>
        <select aria-label="Status Filter" value={statusFilter} onChange={(e) => changeStatusFilter(e.target.value)} style={{ width: 'auto' }}>
          <option value="all">All Statuses</option>
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="declined">Declined</option>
          <option value="cancelled">Cancelled</option>
          <option value="unconfirmed">Waiting for Email Confirmation</option>
        </select>
      </div>
      <p className="muted" style={{ marginTop: 0, fontSize: '.84rem' }}>Changing a payment status saves at once.</p>
      {!reservations.length && (loading || loadError) ? (
        loading && <LoadingSkeleton variant="table" label="Loading reservations…" />
      ) : !reservations.length ? (
        <EmptyState>No facility reservations found.</EmptyState>
      ) : (
        <>
        <div role="region" aria-label="Reservation Requests" tabIndex={0} style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Reservation Requests">
          <thead>
            <tr>
              <th scope="col">Reservation #</th>
              <th scope="col">Facility</th>
              <th scope="col">Event Date</th>
              <th scope="col">Requester</th>
              <th scope="col">Fee / Payment</th>
              <th scope="col">Status</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
              {reservationsPg.pageItems.map((r) => (
                <ReservationRow
                  key={r.id}
                  r={r}
                  busyResId={busyResId}
                  patchReservation={patchReservation}
                  setEditingRes={setEditingRes}
                  loadAll={loadAll}
                />
              ))}
          </tbody>
        </DataTable>
        </div>
        <Pagination
          page={reservationsPg.page}
          totalPages={reservationsPg.totalPages}
          totalItems={reservationsPg.totalItems}
          pageSize={reservationsPg.pageSize}
          onPageChange={reservationsPg.setPage}
          onPageSizeChange={reservationsPg.setPageSize}
        />
        </>
      )}
    </div>
  );
}
