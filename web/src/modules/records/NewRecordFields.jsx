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

/** The grid of short fields on the new-record form. */
export default function NewRecordFields({ newForm, setNewForm }) {
  return (
    <div
      style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
        gap: 12,
      }}
    >
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Document #</div>
        <input
          className="input"
          name="doc_number"
          value={newForm.doc_number}
          onChange={(e) => setNewForm({ ...newForm, doc_number: e.target.value })}
          placeholder="e.g. RES-2026-014"
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Category</div>
        <select
          className="input"
          name="category"
          value={newForm.category}
          onChange={(e) => setNewForm({ ...newForm, category: e.target.value })}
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
          name="status"
          value={newForm.status}
          onChange={(e) => setNewForm({ ...newForm, status: e.target.value })}
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Title (required)</div>
        <input
          className="input"
          required
          name="title"
          value={newForm.title}
          onChange={(e) => setNewForm({ ...newForm, title: e.target.value })}
          placeholder="Document title"
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Counterparty / Vendor</div>
        <input
          className="input"
          name="counterparty"
          value={newForm.counterparty}
          onChange={(e) => setNewForm({ ...newForm, counterparty: e.target.value })}
          placeholder="Vendor or organization"
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Effective Date</div>
        <input
          type="date"
          className="input"
          name="effective_date"
          value={newForm.effective_date}
          onChange={(e) => setNewForm({ ...newForm, effective_date: e.target.value })}
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Expiration Date</div>
        <input
          type="date"
          className="input"
          name="expiration_date"
          value={newForm.expiration_date}
          onChange={(e) => setNewForm({ ...newForm, expiration_date: e.target.value })}
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Renewal Notice (days)</div>
        <input
          type="number"
          min="0"
          className="input"
          name="renewal_notice_days"
          value={newForm.renewal_notice_days}
          onChange={(e) =>
            setNewForm({ ...newForm, renewal_notice_days: e.target.value })
          }
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Tags</div>
        <input
          className="input"
          name="tags"
          value={newForm.tags}
          onChange={(e) => setNewForm({ ...newForm, tags: e.target.value })}
          placeholder="comma-separated tags"
        />
      </label>
    </div>
  );
}
