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

import { getLinkTextWarnings } from '../../../../core/a11y.js';
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';
import NoticeAttachmentFields from './NoticeAttachmentFields.jsx';

export default function NoticeForm({ vm }) {
  const { editHeadingRef, editingId, handleSubmit, form, setForm, categories, saveErr, saving, stopEditing, setTab } = vm;
  return (
    <div className="card">
      <h2 ref={editHeadingRef} tabIndex={-1}>{editingId ? 'Edit Post' : 'Create News, Notice, Bid, or Job Posting'}</h2>
      <form onSubmit={handleSubmit}>
        <div className="row" style={{ marginBottom: '.75rem' }}>
          <div className="field" style={{ flex: 2, minWidth: 220 }}>
            <label htmlFor="notice-title">Title (required)</label>
            <input
              id="notice-title"
              required
              placeholder="e.g. Public Hearing: Zoning Ordinance Amendment / Street Sweeping RFP"
              value={form.title}
              onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, title: value })); }}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: 160 }}>
            <label htmlFor="notice-cat">Category</label>
            <select
              id="notice-cat"
              value={form.category}
              onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, category: value })); }}
            >
              {categories.map((c) => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
          </div>
          <div className="field" style={{ flex: 1, minWidth: 160 }}>
            <label htmlFor="notice-dept">Department (optional)</label>
            <input
              id="notice-dept"
              placeholder="e.g. Public Works, City Clerk"
              value={form.department}
              onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, department: value })); }}
            />
          </div>
        </div>

        <div className="field" style={{ marginBottom: '.75rem' }}>
          <label htmlFor="notice-summary">Short Summary (shown on list cards)</label>
          <input
            id="notice-summary"
            placeholder="1–2 sentence overview for residents or vendors..."
            value={form.summary}
            onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, summary: value })); }}
          />
        </div>

        <div className="field" style={{ marginBottom: '.75rem' }}>
          <label htmlFor="notice-body">Full Details</label>
          <textarea
            id="notice-body"
            rows={4}
            placeholder="Full announcement, hearing time/location, bid specifications, or job qualifications..."
            value={form.body}
            onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, body: value })); }}
          />
          {getLinkTextWarnings(form.body).map((w) => (
            <div key={w} className="muted" role="status" style={{ color: 'var(--cd-amber-800)', fontSize: '.82rem', marginTop: '.25rem' }}>{w}</div>
          ))}
        </div>

        <NoticeAttachmentFields vm={vm} />

        <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
            <input
              type="checkbox"
              style={{ width: 'auto', flexShrink: 0 }}
              checked={form.is_published}
              onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, is_published: checked })); }}
            />
            <span>Published on Public Portal</span>
          </label>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
            <input
              type="checkbox"
              style={{ width: 'auto', flexShrink: 0 }}
              checked={form.is_pinned}
              onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, is_pinned: checked })); }}
            />
            <span>Pin to top</span>
          </label>
        </div>

        <FormError error={saveErr} fields={{ title: 'notice-title', category: 'notice-cat', department: 'notice-dept', summary: 'notice-summary', body: 'notice-body', contact_info: 'notice-contact', attachment_url: 'notice-url', attachment_alt: 'notice-alt', alt_text: 'notice-alt', deadline_at: 'notice-deadline', expires_at: 'notice-expires' }} />
        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={saving}>
            {saving ? 'Saving…' : (editingId ? 'Save Changes' : 'Publish Post')}
          </BusyButton>
          <button
            type="button"
            className="btn"
            onClick={() => { stopEditing(); setTab('list'); }}
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
