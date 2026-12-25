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
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import Pagination from '../../../core/Pagination.jsx';
import RosterRow from './RosterRow.jsx';
import type { Ref } from 'react';
import type useProgramRoster from './useProgramRoster.js';
import type { Program } from '../types.js';

type Roster = ReturnType<typeof useProgramRoster>;

export default function ProgramRoster({
  headingRef: rosterHeadingRef, rosterProg, roster, rosterPg, rosterError, loadingRoster, busyRegId,
  loadRoster, changeStatus, updateRegistration, onClose,
}: Pick<Roster, 'roster' | 'rosterPg' | 'rosterError' | 'loadingRoster' | 'busyRegId' | 'loadRoster' | 'changeStatus' | 'updateRegistration'> & {
  headingRef: Ref<HTMLHeadingElement>;
  rosterProg: Program;
  onClose: () => void;
}) {
  return (
    <div className="card">
      <div className="between wraps-head">
        <div>
          <h2 ref={rosterHeadingRef} tabIndex={-1} className="card-title">Roster: {rosterProg.title}</h2>
          <div className="muted small-text">
            Payment changes save at once. Status changes ask first. Cancelling a confirmed participant automatically promotes the next waitlisted registrant.
          </div>
        </div>
        <div className="actions">
          <a
            className="btn sm"
            href={`/api/calendar/programs/${rosterProg.id}/registrations/export`}
            target="_blank"
            rel="noopener noreferrer"
          >
            Export CSV
          <span className="sr-only"> (opens in new tab)</span></a>
          <button type="button" className="btn sm" aria-label={`Close roster: ${rosterProg.title}`} onClick={onClose}>Close</button>
        </div>
      </div>

      {rosterError ? (
        <div role="alert" className="error-msg">
          The roster could not be loaded: {rosterError}{' '}
          <button type="button" className="btn sm" onClick={() => loadRoster(rosterProg.id)}>Try Again</button>
        </div>
      ) : loadingRoster && !roster.length ? (
        <LoadingSkeleton variant="table" label="Loading roster…" />
      ) : roster.length === 0 ? (
        <EmptyState>No registrations yet.</EmptyState>
      ) : (
        <>
        <div role="region" aria-label="Program roster" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Roster" className="table">
            <thead>
              <tr>
                <th scope="col">Reg #</th>
                <th scope="col">Participant</th>
                <th scope="col">Contact</th>
                <th scope="col">Status</th>
                <th scope="col">Payment</th>
              </tr>
            </thead>
            <tbody>
              {rosterPg.pageItems.map((r) => (
                <RosterRow key={r.id} registration={r} busyRegId={busyRegId} changeStatus={changeStatus} updateRegistration={updateRegistration} />
              ))}
            </tbody>
          </DataTable>
        </div>
        <Pagination
          page={rosterPg.page}
          totalPages={rosterPg.totalPages}
          totalItems={rosterPg.totalItems}
          pageSize={rosterPg.pageSize}
          onPageChange={rosterPg.setPage}
          onPageSizeChange={rosterPg.setPageSize}
        />
        </>
      )}
    </div>
  );
}
