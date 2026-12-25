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

import RecordEditForm from './RecordEditForm.jsx';
import RecordFiles from './RecordFiles.jsx';
import type { UserPayload } from '../../core/types.js';
import type { useRecordActions } from './useRecordActions.js';
import type { useSelectedRecord } from './useSelectedRecord.js';

/** Side panel for the open record. */
export default function RecordDetail({ me, record, actions, canManage, closeDetail }: {
  me?: UserPayload | null;
  record: ReturnType<typeof useSelectedRecord>;
  actions: ReturnType<typeof useRecordActions>;
  canManage: boolean;
  closeDetail: () => void;
}) {
  // RepositoryTab shows this panel only while a record and its form are set.
  const selected = record.selected!;
  const editForm = record.editForm!;
  const { recordHeadingRef, setEditForm, editError } = record;
  return (
    <div className="card stack-lg">
      <div className="head-row">
        <h2 ref={recordHeadingRef} tabIndex={-1} className="card-title shrinkable wrap-anywhere">{selected.title}</h2>
        <button
          type="button"
          className="btn sm"
          onClick={() => closeDetail()}
        >
          Close
        </button>
      </div>

      <RecordEditForm
        selected={selected}
        editForm={editForm}
        setEditForm={setEditForm}
        canManage={canManage}
        editError={editError}
        savingEdit={actions.savingEdit}
        onSubmit={actions.handleSaveEdit}
        onDelete={actions.handleDeleteRecord}
      />

      <RecordFiles
        me={me}
        selected={selected}
        canManage={canManage}
        dragOver={actions.dragOver}
        setDragOver={actions.setDragOver}
        uploading={actions.uploading}
        uploadFiles={actions.uploadFiles}
        handleDeleteFile={actions.handleDeleteFile}
      />
    </div>
  );
}
