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
export default function RecordDetail({ record, actions, canManage, closeDetail }) {
  const { selected, recordHeadingRef, editForm, setEditForm, editError } = record;
  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
        <h2 ref={recordHeadingRef} tabIndex={-1} style={{ margin: 0, minWidth: 0, overflowWrap: 'anywhere' }}>{selected.title}</h2>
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
