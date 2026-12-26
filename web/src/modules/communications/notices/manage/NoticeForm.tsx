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
import { guardNavigation } from '../../../../core/unsavedChanges.js';
import NoticeAttachmentFields from './NoticeAttachmentFields.jsx';
import type { NoticesVm } from './useNoticeEditing.js';

export default function NoticeForm({ vm }: { vm: NoticesVm }) {
  const { editHeadingRef, editingId, handleSubmit, form, setForm, categories, saveErr, saving, stopEditing, setTab } = vm;
  return (
    <div className="card">
      <h2 ref={editHeadingRef} tabIndex={-1}>{editingId ? 'Edit Post' : 'Create News, Notice, Bid, or Job Posting'}</h2>
      <form onSubmit={handleSubmit}>
        <div className="row gap-below">
          <div className="field field-main">
            <label htmlFor="notice-title">Title (required)</label>
            <input
              id="notice-title"
              required
              placeholder="e.g. Public Hearing: Zoning Ordinance Amendment / Street Sweeping RFP"
              value={form.title}
              onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, title: value })); }}
            />
          </div>
          <div className="field field-sm">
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
          <div className="field field-sm">
            <label htmlFor="notice-dept">Department (optional)</label>
            <input
              id="notice-dept"
              placeholder="e.g. Public Works, City Clerk"
              value={form.department}
              onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, department: value })); }}
            />
          </div>
        </div>

        <div className="field gap-below">
          <label htmlFor="notice-summary">Short Summary (shown on list cards)</label>
          <input
            id="notice-summary"
            placeholder="1–2 sentence overview for residents or vendors..."
            value={form.summary}
            onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, summary: value })); }}
          />
        </div>

        <div className="field gap-below">
          <label htmlFor="notice-body">Full Details</label>
          <textarea
            id="notice-body"
            rows={4}
            placeholder="Full announcement, hearing time/location, bid specifications, or job qualifications..."
            value={form.body}
            onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, body: value })); }}
          />
          {getLinkTextWarnings(form.body).map((w) => (
            <div key={w} className="muted text-warn subtitle" role="status">{w}</div>
          ))}
        </div>

        <NoticeAttachmentFields vm={vm} />

        <div className="cluster-section">
          <label className="check-option">
            <input
              type="checkbox"
              className="keep-size"
              checked={form.is_published}
              onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, is_published: checked })); }}
            />
            <span>Published on Public Portal</span>
          </label>
          <label className="check-option">
            <input
              type="checkbox"
              className="keep-size"
              checked={form.is_pinned}
              onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, is_pinned: checked })); }}
            />
            <span>Pin to top</span>
          </label>
          {(!editingId || !vm.baseForm.is_published) && (
            <label className="check-option">
              <input
                type="checkbox"
                className="keep-size"
                checked={form.notify_subscribers}
                onChange={(e) => { const { checked } = e.target; setForm((f) => ({ ...f, notify_subscribers: checked })); }}
              />
              <span>Email News, Notices &amp; Bids Subscribers When Published</span>
            </label>
          )}
        </div>

        <FormError error={saveErr} fields={{ title: 'notice-title', category: 'notice-cat', department: 'notice-dept', summary: 'notice-summary', body: 'notice-body', contact_info: 'notice-contact', attachment_url: 'notice-url', attachment_alt: 'notice-alt', alt_text: 'notice-alt', deadline_at: 'notice-deadline', expires_at: 'notice-expires' }} />
        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={saving}>
            {saving ? 'Saving…' : (editingId ? 'Save Changes' : 'Publish Post')}
          </BusyButton>
          <button
            type="button"
            className="btn"
            onClick={() => guardNavigation(() => { stopEditing(); setTab('list'); })}
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
