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

import { confirmAction } from '../../../../core/ConfirmDialog.jsx';
import DataTable from '../../../../core/DataTable.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import { api } from '../../../../core/api.js';
import CreatePanel from '../../../../core/CreatePanel.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_FAQ } from './constants.js';

export default function FaqsTab({ vm }) {
  const { editFaqId, faqs, faqHeadingRef, saveFaq, faqError, faqForm, setFaqForm, busy, setEditFaqId, loadError, openFaq, loadAll } = vm;
  return (
    <>
      <CreatePanel label="+ Add FAQ" editing={Boolean(editFaqId)} savedCount={faqs.length}>
        <div className="card">
          <h2 ref={faqHeadingRef} tabIndex={-1}>{editFaqId ? 'Edit FAQ' : 'Add Frequently Asked Question'}</h2>
          <form onSubmit={saveFaq}>
            <FormError error={faqError} fields={{ question: 'faq-q', category: 'faq-cat', sort_order: 'faq-sort', answer: 'faq-a' }} />
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 2, minWidth: 220 }}>
                <label htmlFor="faq-q">Question (required)</label>
                <input id="faq-q" required placeholder="e.g. When is brush pickup or garbage day?" value={faqForm.question} onChange={(e) => { const { value } = e.target; setFaqForm((f) => ({ ...f, question: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="faq-cat">Category</label>
                <input id="faq-cat" placeholder="e.g. General, Permits, Utilities" value={faqForm.category} onChange={(e) => { const { value } = e.target; setFaqForm((f) => ({ ...f, category: value })); }} />
              </div>
              <div className="field" style={{ width: 90 }}>
                <label htmlFor="faq-sort">Order</label>
                <input id="faq-sort" type="number" value={faqForm.sort_order} onChange={(e) => { const { value } = e.target; setFaqForm((f) => ({ ...f, sort_order: value })); }} />
              </div>
            </div>
            <div className="field" style={{ marginBottom: '.75rem' }}>
              <label htmlFor="faq-a">Answer</label>
              <textarea id="faq-a" rows={3} placeholder="Clear answer for residents..." value={faqForm.answer} onChange={(e) => { const { value } = e.target; setFaqForm((f) => ({ ...f, answer: value })); }} />
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem', marginBottom: '.85rem' }}>
              <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={faqForm.is_public} onChange={(e) => { const { checked } = e.target; setFaqForm((f) => ({ ...f, is_public: checked })); }} />
              <span>Visible on Public Portal</span>
            </label>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={busy}>
                {busy ? 'Saving…' : (editFaqId ? 'Save FAQ' : 'Add FAQ')}
              </BusyButton>
              {editFaqId && (
                <button type="button" className="btn" onClick={() => { setEditFaqId(null); setFaqForm({ ...EMPTY_FAQ }); }}>
                  Cancel
                </button>
              )}
            </div>
          </form>
        </div>
      </CreatePanel>

      <div className="card">
        <h2>FAQs ({faqs.length})</h2>
        {loadError && faqs.length === 0 ? null : faqs.length === 0 ? (
          <EmptyState>No FAQs added yet.</EmptyState>
        ) : (
          <div role="region" aria-label="FAQs" tabIndex={0} style={{ overflowX: 'auto' }}>
          <DataTable aria-label="FAQs">
            <thead>
              <tr><th scope="col">Question</th><th scope="col">Category</th><th scope="col">Visibility</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
            </thead>
            <tbody>
              {faqs.map((fq) => (
                <tr key={fq.id}>
                  <td>
                    <strong>{fq.question}</strong>
                    {fq.answer && <div className="muted" style={{ fontSize: '.82rem' }}>{fq.answer}</div>}
                  </td>
                  <td><span className="badge neutral">{fq.category}</span></td>
                  <td><span className={`badge ${fq.is_public ? 'active' : 'disabled'}`}>{fq.is_public ? 'Public' : 'Hidden'}</span></td>
                  <td>
                    <RowActions label={`More actions for FAQ ${fq.question}`}>
                      <button type="button" className="btn sm" aria-label={`Edit FAQ ${fq.question}`} onClick={() => openFaq(fq)}>Edit</button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete FAQ ${fq.question}`}
                        onClick={async () => {
                          if (!(await confirmAction(`Delete FAQ "${fq.question}"?`))) return;
                          await api(`/api/directory/faqs/${fq.id}`, { method: 'DELETE' });
                          await loadAll();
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
