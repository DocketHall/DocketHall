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
import NewRecordFields from './NewRecordFields.jsx';
import type { FormEvent } from 'react';
import type { RecordForm } from './recordFields.js';

export default function NewRecordForm({ newForm, setNewForm, onSubmit, createError, savingNew, onCancel }: {
  newForm: RecordForm;
  setNewForm: (form: RecordForm) => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  createError: unknown;
  savingNew: boolean;
  onCancel: () => void;
}) {
  return (
    <form className="card stack" onSubmit={onSubmit}>
      <FormError error={createError} />
      <h2 className="card-title">New Repository Record</h2>
      <NewRecordFields newForm={newForm} setNewForm={setNewForm} />
      <label>
        <div className="muted small-text">Notes</div>
        <textarea
          className="input"
          rows={2}
          name="notes"
          value={newForm.notes}
          onChange={(e) => setNewForm({ ...newForm, notes: e.target.value })}
        />
      </label>
      <label className="check">
        <input
          type="checkbox"
          className="keep-size"
          name="is_public"
          checked={newForm.is_public}
          onChange={(e) => setNewForm({ ...newForm, is_public: e.target.checked })}
        />
        <span>Publish to public repository endpoint</span>
      </label>
      <label className="check">
        <input
          type="checkbox"
          className="keep-size"
          name="auto_unpublish_on_expire"
          checked={newForm.auto_unpublish_on_expire}
          onChange={(e) => setNewForm({ ...newForm, auto_unpublish_on_expire: e.target.checked })}
        />
        <span>Auto-unpublish from Public Portal after Expiration Date</span>
      </label>
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={savingNew}>
          {savingNew ? 'Saving...' : 'Save Record'}
        </BusyButton>
        <button
          type="button"
          className="btn"
          onClick={onCancel}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
