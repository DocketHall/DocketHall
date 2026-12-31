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

import React, { useState } from 'react';
import DataTable from '../../../core/DataTable.jsx';
import LoadError from '../../../core/LoadError.jsx';
import MySubmissionRow from './MySubmissionRow.jsx';
import type { ComponentProps } from 'react';
import type { Submission } from '../types.js';

type RowProps = ComponentProps<typeof MySubmissionRow>;

interface OwnProps extends Pick<RowProps, 'uploadSubmissionFiles' | 'showToast' | 'removeFile' | 'onEdit' | 'onDelete'> {
  submissions: Submission[];
  loaded: boolean;
  loadError: string;
  onRetry: () => void;
}

export default function MySubmissions({
  submissions, loaded, loadError, onRetry, uploadSubmissionFiles, showToast, removeFile, onEdit, onDelete,
}: OwnProps) {
  const [dragRowId, setDragRowId] = useState<number | null>(null);
  if (loaded && !loadError && !submissions.length) return <p className="muted">No submissions yet.</p>;
  return (
    <div className="card">
      <h2>My Submissions</h2>
      <div role="region" tabIndex={0} aria-label="My Submissions" className="scroll-x">
      <DataTable aria-label="My Submissions">
        <thead>
          <tr><th scope="col">Title</th><th scope="col">Requested</th><th scope="col">Status</th><th scope="col">Attachments &amp; Notes</th></tr>
        </thead>
        <tbody>
          {loadError && <tr><td colSpan={4} className="muted"><LoadError message={loadError} onRetry={onRetry} /></td></tr>}
          {!loaded ? (
            !loadError && <tr><td colSpan={4} className="muted"><span role="status">Loading…</span></td></tr>
          ) : submissions.map(s => (
            <MySubmissionRow
              key={s.id}
              submission={s}
              dragging={dragRowId === s.id}
              setDragRowId={setDragRowId}
              uploadSubmissionFiles={uploadSubmissionFiles}
              showToast={showToast}
              removeFile={removeFile}
              onEdit={onEdit}
              onDelete={onDelete}
            />
          ))}
        </tbody>
      </DataTable>
      </div>
    </div>
  );
}
