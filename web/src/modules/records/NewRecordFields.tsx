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
import WordOptions from '../../core/WordOptions.jsx';
import type { UseFormRegister } from 'react-hook-form';
import type { RecordForm } from './recordFields.js';

/** The grid of short fields on the new-record form. */
export default function NewRecordFields({ register }: { register: UseFormRegister<RecordForm> }) {
  const categories = useContext(CategoriesContext);
  return (
    <div className="card-grid">
      <label>
        <div className="muted small-text">Document #</div>
        <input className="input" placeholder="e.g. RES-2026-014" {...register('doc_number')} />
      </label>
      <label>
        <div className="muted small-text">Category</div>
        <select className="input" {...register('category')}>
          {categories.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </label>
      <label>
        <div className="muted small-text">Status</div>
        <select className="input" {...register('status')}>
          <WordOptions kind="record_status" />
        </select>
      </label>
      <label>
        <div className="muted small-text">Title<RequiredMark /></div>
        <input className="input" required placeholder="Document title" {...register('title')} />
      </label>
      <label>
        <div className="muted small-text">Counterparty / Vendor</div>
        <input className="input" placeholder="Vendor or organization" {...register('counterparty')} />
      </label>
      <label>
        <div className="muted small-text">Effective Date</div>
        <input type="date" className="input" {...register('effective_date')} />
        <div className="muted small-text">Residents find a public record under this year. Without one, it is listed as Undated.</div>
      </label>
      <label>
        <div className="muted small-text">Expiration Date</div>
        <input type="date" className="input" {...register('expiration_date')} />
      </label>
      <label>
        <div className="muted small-text">Renewal Notice (days)</div>
        <input type="number" min="0" className="input" {...register('renewal_notice_days')} />
      </label>
      <label>
        <div className="muted small-text">Tags</div>
        <input className="input" placeholder="comma-separated tags" {...register('tags')} />
      </label>
    </div>
  );
}
