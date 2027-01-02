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

import React from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import CreatePanel from '../../../core/CreatePanel.jsx';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import LoadError from '../../../core/LoadError.jsx';
import RowActions from '../../../core/RowActions.jsx';
import Tag from '../../../core/Tag.jsx';
import { api } from '../../../core/api.js';
import { listOf, refresh } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { useOpenRow, useRowForm } from '../rowForm.js';
import type { CityFeeOut } from '../../../core/apiTypes/index.js';

/** A fee as its form holds it: the order is text while it is typed. */
type FeeDraft = Omit<CityFeeOut, 'id' | 'created_at' | 'updated_at' | 'sort_order'> & { sort_order: number | string };

const EMPTY_FEE: FeeDraft = { category: '', name: '', fee: '', note: '', sort_order: 0, is_public: true };

/** The fees that staff list themselves. The public schedule adds those that the modules charge. */
export default function FeesTab() {
  const { data, error, reload } = useApi<CityFeeOut[]>('/api/fees', { fallback: 'Fees could not be loaded' });
  const fees = listOf(data);
  const { row, open, close, headingRef } = useOpenRow('fee', fees);
  const form = useRowForm({
    path: '/api/fees', area: '/api/fees', blank: EMPTY_FEE, row, added: 'Fee added', updated: 'Fee updated', onClose: close,
  });
  if (error) return <LoadError what="Fees" message={error} onRetry={reload} />;
  return (
    <>
      <p className="muted">
        The <a href="/fees">public fee schedule</a> already lists the fees of permits, rentals and programs, as they are charged.
        Add here only what is charged in no other place, such as copies.
      </p>
      <CreatePanel label="+ Add Fee" editing={Boolean(row)} savedCount={fees.length}>
        <div className="card">
          <h2 ref={headingRef} tabIndex={-1}>{row ? 'Edit Fee' : 'Add Fee'}</h2>
          <Form of={form}>
            <div className="row gap-below">
              <Field label="Fee For" className="field-main" required>
                <input id="fee-name" placeholder="e.g. Returned check" {...form.register('name')} />
              </Field>
              <Field label="Amount" className="field-sm" required>
                <input id="fee-amount" placeholder="e.g. $30.00 or 25 cents per page" {...form.register('fee')} />
              </Field>
              <div className="field field-sm">
                <label htmlFor="fee-category">Category</label>
                <input id="fee-category" placeholder="e.g. Administration" {...form.register('category')} />
              </div>
              <div className="field input-xs">
                <label htmlFor="fee-sort">Order</label>
                <input id="fee-sort" type="number" {...form.register('sort_order')} />
              </div>
            </div>
            <div className="field gap-below">
              <label htmlFor="fee-note">Note (optional)</label>
              <input id="fee-note" placeholder="e.g. Set by Ordinance 2026-01" {...form.register('note')} />
            </div>
            <label className="check-option gap-below">
              <input type="checkbox" className="keep-size" {...form.register('is_public')} />
              <span>Visible on Public Portal</span>
            </label>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={form.busy}>
                {form.busy ? 'Saving…' : (row ? 'Save Fee' : 'Add Fee')}
              </BusyButton>
              {row && <button type="button" className="btn" onClick={close}>Cancel</button>}
            </div>
          </Form>
        </div>
      </CreatePanel>

      <div className="card">
        <h2>Other Fees ({fees.length})</h2>
        {fees.length === 0 ? <EmptyState>No other fees added yet.</EmptyState> : (
          <div role="region" tabIndex={0} aria-label="Other fees" className="scroll-x">
            <DataTable aria-label="Other fees">
              <thead>
                <tr><th scope="col">Fee For</th><th scope="col">Amount</th><th scope="col">Category</th><th scope="col">Visibility</th><th scope="col" className="input-sm">Actions</th></tr>
              </thead>
              <tbody>
                {fees.map((f) => (
                  <tr key={f.id}>
                    <td>
                      <strong>{f.name}</strong>
                      {f.note && <div className="muted small-text">{f.note}</div>}
                    </td>
                    <td>{f.fee}</td>
                    <td><Tag>{f.category}</Tag></td>
                    <td><Tag tone={f.is_public ? 'ok' : 'danger'}>{f.is_public ? 'Public' : 'Hidden'}</Tag></td>
                    <td>
                      <RowActions label={`More actions for fee ${f.name}`}>
                        <button type="button" className="btn sm" aria-label={`Edit fee ${f.name}`} onClick={() => open(f)}>Edit</button>
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Delete fee ${f.name}`}
                          onClick={async () => {
                            await api(`/api/fees/${f.id}`, { method: 'DELETE' });
                            await refresh('/api/fees');
                          }}
                        >
                          Delete
                        </button>
                      </RowActions>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>
    </>
  );
}
