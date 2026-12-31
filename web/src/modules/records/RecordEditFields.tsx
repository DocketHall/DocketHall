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
import { useWatch } from 'react-hook-form';
import { CategoriesContext } from './recordFields.js';
import WordOptions from '../../core/WordOptions.jsx';
import type { AppForm } from '../../core/form.js';
import type { RecordForm } from './recordFields.js';

/** The editable fields of the open record. */
export default function RecordEditFields({ form: { register, control }, canManage }: { form: AppForm<RecordForm>; canManage: boolean }) {
  const used = useContext(CategoriesContext);
  const category = useWatch({ control, name: 'category' });
  // A select shows its first choice for a value it lacks, which would look like the record had another category.
  const categories = used.includes(category) ? used : [...used, category];
  return (
    <>
      <div className="cluster">
        <label className="field-sm">
          <div className="muted small-text">Doc #</div>
          <input className="input" disabled={!canManage} {...register('doc_number')} />
        </label>
        <label className="field-sm">
          <div className="muted small-text">Category</div>
          <select className="input" disabled={!canManage} value={category} {...register('category')}>
            {categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </label>
        <label className="field-sm">
          <div className="muted small-text">Status</div>
          <select className="input" disabled={!canManage} {...register('status')}>
            <WordOptions kind="record_status" />
          </select>
        </label>
        <label className="field-sm">
          <div className="muted small-text">Renewal Notice (days)</div>
          <input type="number" min="0" className="input" disabled={!canManage} {...register('renewal_notice_days')} />
        </label>
        <label className="field-sm">
          <div className="muted small-text">Effective Date</div>
          <input type="date" className="input" disabled={!canManage} {...register('effective_date')} />
          <div className="muted small-text">Residents find a public record under this year. Without one, it is listed as Undated.</div>
        </label>
        <label className="field-sm">
          <div className="muted small-text">Expiration Date</div>
          <input type="date" className="input" disabled={!canManage} {...register('expiration_date')} />
        </label>
      </div>
      <label>
        <div className="muted small-text">Title</div>
        <input className="input" disabled={!canManage} {...register('title')} />
      </label>
      <label>
        <div className="muted small-text">Counterparty</div>
        <input className="input" disabled={!canManage} {...register('counterparty')} />
      </label>
      <label>
        <div className="muted small-text">Tags</div>
        <input className="input" disabled={!canManage} {...register('tags')} />
      </label>
      <label>
        <div className="muted small-text">Notes</div>
        <textarea className="input" rows={2} disabled={!canManage} {...register('notes')} />
      </label>
      <label className="check">
        <input type="checkbox" className="keep-size" disabled={!canManage} {...register('is_public')} />
        <span>Publicly visible</span>
      </label>
      <label className="check">
        <input type="checkbox" className="keep-size" disabled={!canManage} {...register('auto_unpublish_on_expire')} />
        <span>Auto-unpublish from Public Portal after Expiration Date</span>
      </label>
    </>
  );
}
