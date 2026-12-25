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
import type { FormEvent } from 'react';
import type { RecordForm } from './recordFields.js';
import type { RepositoryRecord } from './types.js';

export default function RecordEditForm({ selected, editForm, setEditForm, canManage, editError, savingEdit, onSubmit, onDelete }: {
  selected: RepositoryRecord;
  editForm: RecordForm;
  setEditForm: (form: RecordForm) => void;
  canManage: boolean;
  editError: unknown;
  savingEdit: boolean;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  onDelete: (rec: RepositoryRecord) => void;
}) {
  return (
    <form onSubmit={onSubmit} className="stack">
      <FormError error={editError} />
      <RecordEditFields editForm={editForm} setEditForm={setEditForm} canManage={canManage} />

      {canManage && (
        <div className="between">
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
