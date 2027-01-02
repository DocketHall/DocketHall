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
import Pagination, { type usePagination } from '../../core/Pagination.jsx';
import ReservationRow from './ReservationRow.jsx';
import type { useReservationActions } from './useReservationActions.js';
import type { Reservation } from './types.js';
import WordOptions from '../../core/WordOptions.jsx';

export default function ReservationsPanel({
  reservations, reservationsPg, statusFilter, changeStatusFilter, loading, loadError,
  busyResId, patchReservation, setEditingRes, setDepositRes, setAgreementRes,
}: {
  reservations: Reservation[];
  reservationsPg: ReturnType<typeof usePagination<Reservation>>;
  statusFilter: string;
  changeStatusFilter: (status: string) => void;
  loading: boolean;
  loadError: string;
  busyResId: number | null;
  patchReservation: ReturnType<typeof useReservationActions>['patchReservation'];
  setEditingRes: (reservation: Reservation) => void;
  setDepositRes: (reservation: Reservation) => void;
  setAgreementRes: (reservation: Reservation) => void;
}) {
  return (
    <div className="card">
      <div className="between gap-below">
        <h2 className="card-title">Reservation Requests</h2>
        <select aria-label="Status Filter" value={statusFilter} onChange={(e) => changeStatusFilter(e.target.value)} className="inline-select">
          <option value="all">All Statuses</option>
          <WordOptions kind="reservation_status" only={['pending', 'approved', 'declined', 'cancelled', 'unconfirmed']} />
          <option value="deposit_to_return">Deposit to return</option>
        </select>
      </div>
      <p className="muted small-text">Changing a payment status saves at once. Approving, declining, cancelling or restoring emails the person who asked.</p>
      {!reservations.length && (loading || loadError) ? (
        loading && <LoadingSkeleton variant="table" label="Loading reservations…" />
      ) : !reservations.length ? (
        <EmptyState>No facility reservations found.</EmptyState>
      ) : (
        <>
        <div role="region" aria-label="Reservation Requests" tabIndex={0} className="scroll-x">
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
                  setDepositRes={setDepositRes}
                  setAgreementRes={setAgreementRes}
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
