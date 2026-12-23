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

import { CATEGORIES, STATUSES } from './recordFields.js';

/** The editable fields of the open record. */
export default function RecordEditFields({ editForm, setEditForm, canManage }) {
  return (
    <>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 8 }}>
        <label>
          <div className="muted" style={{ fontSize: '.75rem' }}>Doc #</div>
          <input
            className="input"
            disabled={!canManage}
            name="doc_number"
            value={editForm.doc_number}
            onChange={(e) => setEditForm({ ...editForm, doc_number: e.target.value })}
          />
        </label>
        <label>
          <div className="muted" style={{ fontSize: '.75rem' }}>Category</div>
          <select
            className="input"
            disabled={!canManage}
            name="category"
            value={editForm.category}
            onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
          >
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          <div className="muted" style={{ fontSize: '.75rem' }}>Status</div>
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
        <label>
          <div className="muted" style={{ fontSize: '.75rem' }}>Renewal Notice (days)</div>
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
        <label>
          <div className="muted" style={{ fontSize: '.75rem' }}>Effective Date</div>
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
        </label>
        <label>
          <div className="muted" style={{ fontSize: '.75rem' }}>Expiration Date</div>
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
        <div className="muted" style={{ fontSize: '.75rem' }}>Title</div>
        <input
          className="input"
          disabled={!canManage}
          name="title"
          value={editForm.title}
          onChange={(e) => setEditForm({ ...editForm, title: e.target.value })}
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Counterparty</div>
        <input
          className="input"
          disabled={!canManage}
          name="counterparty"
          value={editForm.counterparty}
          onChange={(e) => setEditForm({ ...editForm, counterparty: e.target.value })}
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Tags</div>
        <input
          className="input"
          disabled={!canManage}
          name="tags"
          value={editForm.tags}
          onChange={(e) => setEditForm({ ...editForm, tags: e.target.value })}
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Notes</div>
        <textarea
          className="input"
          rows={2}
          disabled={!canManage}
          name="notes"
          value={editForm.notes}
          onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })}
        />
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
        <input
          type="checkbox"
          style={{ width: 'auto', flexShrink: 0 }}
          disabled={!canManage}
          name="is_public"
          checked={editForm.is_public}
          onChange={(e) => setEditForm({ ...editForm, is_public: e.target.checked })}
        />
        <span>Publicly visible</span>
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
        <input
          type="checkbox"
          style={{ width: 'auto', flexShrink: 0 }}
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
