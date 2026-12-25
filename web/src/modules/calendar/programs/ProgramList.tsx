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
import LiveStatus from '../../../core/LiveStatus.jsx';
import Pagination, { type usePagination } from '../../../core/Pagination.jsx';
import ProgramRow from './ProgramRow.jsx';
import type { Program } from '../types.js';

export default function ProgramList({
  programs, programsPg, loading, loadError, loadPrograms, openRoster, startEdit, deleteProgram,
}: {
  programs: Program[];
  programsPg: ReturnType<typeof usePagination> & { pageItems: Program[] };
  loading: boolean;
  loadError: string;
  loadPrograms: () => void;
  openRoster: (program: Program) => void;
  startEdit: (program: Program) => void;
  deleteProgram: (program: Program) => void;
}) {
  return (
    <div className="card">
      <h2>Programs &amp; Activities ({programs.length})</h2>
      {loadError && (
        <div role="alert" className="error-msg">
          Programs could not be loaded: {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadPrograms}>Try Again</button>
        </div>
      )}
      {!programs.length ? (
        !loadError && <LiveStatus className="muted">{loading ? 'Loading programs…' : 'No programs created yet.'}</LiveStatus>
      ) : (
        <>
        <div role="region" aria-label="Programs & Activities" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Programs & Activities" className="table">
            <thead>
              <tr>
                <th scope="col">Program</th>
                <th scope="col">Schedule &amp; Dates</th>
                <th scope="col">Enrollment</th>
                <th scope="col">Fee</th>
                <th scope="col">Status</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {programsPg.pageItems.map((p) => (
                <ProgramRow key={p.id} program={p} openRoster={openRoster} startEdit={startEdit} deleteProgram={deleteProgram} />
              ))}
            </tbody>
          </DataTable>
        </div>
        <Pagination
          page={programsPg.page}
          totalPages={programsPg.totalPages}
          totalItems={programsPg.totalItems}
          pageSize={programsPg.pageSize}
          onPageChange={programsPg.setPage}
          onPageSizeChange={programsPg.setPageSize}
        />
        </>
      )}
    </div>

  );
}
