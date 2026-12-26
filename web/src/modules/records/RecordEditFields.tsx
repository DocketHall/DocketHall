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

import { useContext } from 'react';
import { CategoriesContext, STATUSES } from './recordFields.js';
import type { RecordForm } from './recordFields.js';

/** The editable fields of the open record. */
export default function RecordEditFields({ editForm, setEditForm, canManage }: {
  editForm: RecordForm;
  setEditForm: (form: RecordForm) => void;
  canManage: boolean;
}) {
  const used = useContext(CategoriesContext);
  // A select shows its first choice for a value it lacks, which would look like the record had another category.
  const categories = used.includes(editForm.category) ? used : [...used, editForm.category];
  return (
    <>
      <div className="cluster">
        <label className="field-sm">
          <div className="muted small-text">Doc #</div>
          <input
            className="input"
            disabled={!canManage}
            name="doc_number"
            value={editForm.doc_number}
            onChange={(e) => setEditForm({ ...editForm, doc_number: e.target.value })}
          />
        </label>
        <label className="field-sm">
          <div className="muted small-text">Category</div>
          <select
            className="input"
            disabled={!canManage}
            name="category"
            value={editForm.category}
            onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
          >
            {categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </label>
        <label className="field-sm">
          <div className="muted small-text">Status</div>
          <select
            className="input"
            disabled={!canManage}
            name="status"
            value={editForm.status}
            onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </label>
        <label className="field-sm">
          <div className="muted small-text">Renewal Notice (days)</div>
          <input
            type="number"
            min="0"
            className="input"
            disabled={!canManage}
            name="renewal_notice_days"
            value={editForm.renewal_notice_days}
            onChange={(e) =>
              setEditForm({ ...editForm, renewal_notice_days: e.target.value })
            }
          />
        </label>
        <label className="field-sm">
          <div className="muted small-text">Effective Date</div>
          <input
            type="date"
            className="input"
            disabled={!canManage}
            name="effective_date"
            value={editForm.effective_date}
            onChange={(e) =>
              setEditForm({ ...editForm, effective_date: e.target.value })
            }
          />
          <div className="muted small-text">Residents find a public record under this year. Without one, it is filed under the year it was added.</div>
        </label>
        <label className="field-sm">
          <div className="muted small-text">Expiration Date</div>
          <input
            type="date"
            className="input"
            disabled={!canManage}
            name="expiration_date"
            value={editForm.expiration_date}
            onChange={(e) =>
              setEditForm({ ...editForm, expiration_date: e.target.value })
            }
          />
        </label>
      </div>
      <label>
        <div className="muted small-text">Title</div>
        <input
          className="input"
          disabled={!canManage}
          name="title"
          value={editForm.title}
          onChange={(e) => setEditForm({ ...editForm, title: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Counterparty</div>
        <input
          className="input"
          disabled={!canManage}
          name="counterparty"
          value={editForm.counterparty}
          onChange={(e) => setEditForm({ ...editForm, counterparty: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Tags</div>
        <input
          className="input"
          disabled={!canManage}
          name="tags"
          value={editForm.tags}
          onChange={(e) => setEditForm({ ...editForm, tags: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Notes</div>
        <textarea
          className="input"
          rows={2}
          disabled={!canManage}
          name="notes"
          value={editForm.notes}
          onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })}
        />
      </label>
      <label className="check">
        <input
          type="checkbox"
          className="keep-size"
          disabled={!canManage}
          name="is_public"
          checked={editForm.is_public}
          onChange={(e) => setEditForm({ ...editForm, is_public: e.target.checked })}
        />
        <span>Publicly visible</span>
      </label>
      <label className="check">
        <input
          type="checkbox"
          className="keep-size"
          disabled={!canManage}
          name="auto_unpublish_on_expire"
          checked={editForm.auto_unpublish_on_expire}
          onChange={(e) => setEditForm({ ...editForm, auto_unpublish_on_expire: e.target.checked })}
        />
        <span>Auto-unpublish from Public Portal after Expiration Date</span>
      </label>
    </>
  );
}
