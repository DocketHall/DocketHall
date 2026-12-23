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

import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import RecordEditFields from './RecordEditFields.jsx';

export default function RecordEditForm({ selected, editForm, setEditForm, canManage, editError, savingEdit, onSubmit, onDelete }) {
  return (
    <form onSubmit={onSubmit} style={{ display: 'grid', gap: 10 }}>
      <FormError error={editError} />
      <RecordEditFields editForm={editForm} setEditForm={setEditForm} canManage={canManage} />

      {canManage && (
        <div style={{ display: 'flex', gap: 8, justifyContent: 'space-between' }}>
          <BusyButton type="submit" className="btn primary" busy={savingEdit}>
            {savingEdit ? 'Saving...' : 'Save Changes'}
          </BusyButton>
          <button
            type="button"
            className="btn danger"
            onClick={() => onDelete(selected)}
          >
            Delete Record
          </button>
        </div>
      )}
    </form>
  );
}
