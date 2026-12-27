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
import RequiredMark from '../../core/RequiredMark.jsx';
import { CategoriesContext } from './recordFields.js';
import type { RecordForm } from './recordFields.js';
import WordOptions from '../../core/WordOptions.jsx';

/** The grid of short fields on the new-record form. */
export default function NewRecordFields({ newForm, setNewForm }: {
  newForm: RecordForm;
  setNewForm: (form: RecordForm) => void;
}) {
  const categories = useContext(CategoriesContext);
  return (
    <div
      className="card-grid"
    >
      <label>
        <div className="muted small-text">Document #</div>
        <input
          className="input"
          name="doc_number"
          value={newForm.doc_number}
          onChange={(e) => setNewForm({ ...newForm, doc_number: e.target.value })}
          placeholder="e.g. RES-2026-014"
        />
      </label>
      <label>
        <div className="muted small-text">Category</div>
        <select
          className="input"
          name="category"
          value={newForm.category}
          onChange={(e) => setNewForm({ ...newForm, category: e.target.value })}
        >
          {categories.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </label>
      <label>
        <div className="muted small-text">Status</div>
        <select
          className="input"
          name="status"
          value={newForm.status}
          onChange={(e) => setNewForm({ ...newForm, status: e.target.value })}
        >
          <WordOptions kind="record_status" />
        </select>
      </label>
      <label>
        <div className="muted small-text">Title<RequiredMark /></div>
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
        <div className="muted small-text">Counterparty / Vendor</div>
        <input
          className="input"
          name="counterparty"
          value={newForm.counterparty}
          onChange={(e) => setNewForm({ ...newForm, counterparty: e.target.value })}
          placeholder="Vendor or organization"
        />
      </label>
      <label>
        <div className="muted small-text">Effective Date</div>
        <input
          type="date"
          className="input"
          name="effective_date"
          value={newForm.effective_date}
          onChange={(e) => setNewForm({ ...newForm, effective_date: e.target.value })}
        />
          <div className="muted small-text">Residents find a public record under this year. Without one, it is filed under the year it was added.</div>
      </label>
      <label>
        <div className="muted small-text">Expiration Date</div>
        <input
          type="date"
          className="input"
          name="expiration_date"
          value={newForm.expiration_date}
          onChange={(e) => setNewForm({ ...newForm, expiration_date: e.target.value })}
        />
      </label>
      <label>
        <div className="muted small-text">Renewal Notice (days)</div>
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
        <div className="muted small-text">Tags</div>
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
