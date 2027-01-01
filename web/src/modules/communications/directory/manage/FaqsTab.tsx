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

import DataTable from '../../../../core/DataTable.jsx';
import Field from '../../../../core/Field.jsx';
import Tag from '../../../../core/Tag.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import { api } from '../../../../core/api.js';
import { refresh } from '../../../../core/loaded.js';
import CreatePanel from '../../../../core/CreatePanel.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import Form from '../../../../core/Form.jsx';
import { formPayload } from '../../../../core/formFields.js';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_FAQ, type FaqDraft } from './constants.js';
import type { Faq } from '../../types.js';
import { useOpenRow, useRowForm } from '../../rowForm.js';

const payloadOf = (values: FaqDraft) => {
  const payload = formPayload(EMPTY_FAQ, values);
  return { ...payload, category: payload.category || EMPTY_FAQ.category };
};

export default function FaqsTab({ faqs, loadError }: { faqs: Faq[]; loadError: string }) {
  const { row, open, close, headingRef } = useOpenRow('faq', faqs);
  const form = useRowForm({
    path: '/api/directory/faqs', area: '/api/directory', blank: EMPTY_FAQ, row, payloadOf, added: 'FAQ added', updated: 'FAQ updated', onClose: close,
  });
  return (
    <>
      <CreatePanel label="+ Add FAQ" editing={Boolean(row)} savedCount={faqs.length}>
        <div className="card">
          <h2 ref={headingRef} tabIndex={-1}>{row ? 'Edit FAQ' : 'Add Frequently Asked Question'}</h2>
          <Form of={form}>
            <div className="row gap-below">
              <Field label="Question" className="field-main" required>
                <input id="faq-q" placeholder="e.g. When is brush pickup or garbage day?" {...form.register('question')} />
              </Field>
              <div className="field field-sm">
                <label htmlFor="faq-cat">Category</label>
                <input id="faq-cat" placeholder="e.g. General, Permits, Utilities" {...form.register('category')} />
              </div>
              <div className="field input-xs">
                <label htmlFor="faq-sort">Order</label>
                <input id="faq-sort" type="number" {...form.register('sort_order')} />
              </div>
            </div>
            <div className="field gap-below">
              <label htmlFor="faq-a">Answer</label>
              <textarea id="faq-a" rows={3} placeholder="Clear answer for residents..." {...form.register('answer')} />
            </div>
            <label className="check-option gap-below">
              <input type="checkbox" className="keep-size" {...form.register('is_public')} />
              <span>Visible on Public Portal</span>
            </label>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={form.busy}>
                {form.busy ? 'Saving…' : (row ? 'Save FAQ' : 'Add FAQ')}
              </BusyButton>
              {row && (
                <button type="button" className="btn" onClick={close}>
                  Cancel
                </button>
              )}
            </div>
          </Form>
        </div>
      </CreatePanel>

      <div className="card">
        <h2>FAQs ({faqs.length})</h2>
        {loadError && faqs.length === 0 ? null : faqs.length === 0 ? (
          <EmptyState>No FAQs added yet.</EmptyState>
        ) : (
          <div role="region" aria-label="FAQs" tabIndex={0} className="scroll-x">
          <DataTable aria-label="FAQs">
            <thead>
              <tr><th scope="col">Question</th><th scope="col">Category</th><th scope="col">Visibility</th><th scope="col" className="input-sm">Actions</th></tr>
            </thead>
            <tbody>
              {faqs.map((fq) => (
                <tr key={fq.id}>
                  <td>
                    <strong>{fq.question}</strong>
                    {fq.answer && <div className="muted small-text">{fq.answer}</div>}
                  </td>
                  <td><Tag>{fq.category}</Tag></td>
                  <td><Tag tone={fq.is_public ? 'ok' : 'danger'}>{fq.is_public ? 'Public' : 'Hidden'}</Tag></td>
                  <td>
                    <RowActions label={`More actions for FAQ ${fq.question}`}>
                      <button type="button" className="btn sm" aria-label={`Edit FAQ ${fq.question}`} onClick={() => open(fq)}>Edit</button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete FAQ ${fq.question}`}
                        onClick={async () => {
                          await api(`/api/directory/faqs/${fq.id}`, { method: 'DELETE' });
                          await refresh('/api/directory');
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
