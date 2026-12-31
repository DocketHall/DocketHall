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

import CsvLink from '../../../../core/CsvLink.jsx';
import LoadError from '../../../../core/LoadError.jsx';
import DataTable from '../../../../core/DataTable.jsx';
import LoadingSkeleton from '../../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import Pagination, { usePagination } from '../../../../core/Pagination.jsx';
import type { Ref } from 'react';
import { api } from '../../../../core/api.js';
import { listOf } from '../../../../core/loaded.js';
import { useRows } from '../../../../core/useApi.js';
import type { FormSubmissionOut } from '../../../../core/apiTypes/index.js';
import ResponseRow from './ResponseRow.jsx';
import type { CityForm, FormSubmission } from '../../types.js';

interface FormResponsesProps {
  form: CityForm;
  headingRef: Ref<HTMLHeadingElement>;
  onClose: () => void;
}

export default function FormResponses({ form, headingRef, onClose }: FormResponsesProps) {
  const responses = useRows<FormSubmissionOut>(`/api/forms/${form.id}/submissions`);
  const pg = usePagination(listOf(responses.data), 25);
  const updateSubmission = async (id: number, change: Partial<FormSubmission>, opened?: Partial<FormSubmission>) => {
    await api(`/api/forms/submissions/${id}`, { method: 'PATCH', body: JSON.stringify(change), opened });
    responses.change((rows) => rows.map((row) => (row.id === id ? { ...row, ...change } : row)));
  };
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 ref={headingRef} tabIndex={-1} className="flush">Responses: {form.title} ({pg.totalItems})</h2>
        <div className="actions">
          <CsvLink className="btn sm" href={`/api/forms/${form.id}/submissions.csv`}>Export CSV</CsvLink>
          <button
            type="button"
            className="btn sm"
            onClick={onClose}
          >
            Close
          </button>
        </div>
      </div>
      {responses.error ? (
        <LoadError what="Responses" message={responses.error} onRetry={responses.reload} />
      ) : responses.loading ? (
        <LoadingSkeleton variant="table" label="Loading responses…" />
      ) : pg.totalItems === 0 ? (
        <EmptyState>No submissions yet.</EmptyState>
      ) : (
        <>
        <p id="forms-autosave-hint" className="muted">A response's status saves as soon as you change it.</p>
        <div role="region" tabIndex={0} aria-label={`Responses for ${form.title}`} className="scroll-x">
        <DataTable aria-label={`Responses for ${form.title}`}>
          <thead>
            <tr><th scope="col">Submitted</th><th scope="col">Submitter</th><th scope="col">Responses</th><th scope="col">Status</th></tr>
          </thead>
          <tbody>
            {pg.pageItems.map((s) => (
              <ResponseRow key={s.id} s={s} selectedForm={form} updateSubmission={updateSubmission} />
            ))}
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
        </>
      )}
    </div>
  );
}
