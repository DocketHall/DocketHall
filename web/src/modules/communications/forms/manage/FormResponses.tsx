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

import DataTable from '../../../../core/DataTable.jsx';
import LoadingSkeleton from '../../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import { pushAppUrl } from '../../../../core/useUrlTab.js';
import Pagination from '../../../../core/Pagination.jsx';
import ResponseRow from './ResponseRow.jsx';
import type { FormsVm, LoadSubmissions } from './useFormsEditor.js';
import type { CityForm } from '../../types.js';

/** The screen's state while a form's responses are open. */
export type OpenFormVm = FormsVm & { selectedForm: CityForm };

export default function FormResponses({ vm, loadSubmissions }: { vm: OpenFormVm; loadSubmissions: LoadSubmissions }) {
  const { responsesHeadingRef, selectedForm, submissions, setSelectedForm, subsError, subsLoading, subPg, updateSubmission } = vm;
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 ref={responsesHeadingRef} tabIndex={-1} className="flush">Responses: {selectedForm.title} ({submissions.length})</h2>
        <div className="actions">
          <a className="btn sm" href={`/api/forms/${selectedForm.id}/submissions.csv`} target="_blank" rel="noreferrer">Export CSV<span className="sr-only"> (opens in new tab)</span></a>
          <button
            type="button"
            className="btn sm"
            onClick={() => {
              setSelectedForm(null);
              if (location.pathname !== '/app/forms-manage') pushAppUrl('/app/forms-manage');
            }}
          >
            Close
          </button>
        </div>
      </div>
      {subsError ? (
        <div role="alert" className="error-msg">
          Responses could not be loaded: {subsError}{' '}
          <button type="button" className="btn sm" onClick={() => loadSubmissions(selectedForm, false)}>Try Again</button>
        </div>
      ) : subsLoading ? (
        <LoadingSkeleton variant="table" label="Loading responses…" />
      ) : submissions.length === 0 ? (
        <EmptyState>No submissions yet.</EmptyState>
      ) : (
        <>
        <p id="forms-autosave-hint" className="muted">A response's status saves as soon as you change it.</p>
        <div role="region" tabIndex={0} aria-label={`Responses for ${selectedForm.title}`} className="scroll-x">
        <DataTable aria-label={`Responses for ${selectedForm.title}`}>
          <thead>
            <tr><th scope="col">Submitted</th><th scope="col">Submitter</th><th scope="col">Responses</th><th scope="col">Status</th></tr>
          </thead>
          <tbody>
            {subPg.pageItems.map((s) => (
              <ResponseRow key={s.id} s={s} selectedForm={selectedForm} updateSubmission={updateSubmission} />
            ))}
          </tbody>
        </DataTable>
        </div>
        <Pagination
          page={subPg.page}
          totalPages={subPg.totalPages}
          totalItems={subPg.totalItems}
          pageSize={subPg.pageSize}
          onPageChange={subPg.setPage}
          onPageSizeChange={subPg.setPageSize}
        />
        </>
      )}
    </div>
  );
}
