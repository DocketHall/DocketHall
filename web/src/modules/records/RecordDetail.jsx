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

/** Side panel for the open record. */
export default function RecordDetail({ me, record, actions, canManage, closeDetail }) {
  const { selected, recordHeadingRef, editForm, setEditForm, editError } = record;
  return (
    <div className="card u-display-flex u-dir-column u-gap-14px">
      <div className="u-display-flex u-justify-space-between u-items-flex-start u-gap-12px">
        <h2 ref={recordHeadingRef} tabIndex={-1} className="u-m-0 u-minw-0 u-overflow-wrap-anywhere">{selected.title}</h2>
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
