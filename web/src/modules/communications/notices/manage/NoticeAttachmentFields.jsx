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

import { IMAGE_FILE_RE } from './constants.js';

export default function NoticeAttachmentFields({ vm }) {
  const { form, setForm, fileInputKey, handleFileChosen, pdfWarn, attachFile, storedFile, baseForm, editingId } = vm;
  const hasPicture = attachFile
    ? IMAGE_FILE_RE.test(attachFile.name)
    : IMAGE_FILE_RE.test(storedFile) && form.attachment_url === baseForm.attachment_url;
  // The server refuses to publish, or to add a picture to a live post, without a description.
  const needsDescription = hasPicture && form.is_published && (Boolean(attachFile) || !editingId || !baseForm.is_published);
  return (
    <div className="row" style={{ marginBottom: '.75rem' }}>
      <div className="field" style={{ flex: 1, minWidth: 180 }}>
        <label htmlFor="notice-contact">Contact / How to Apply or Submit</label>
        <input
          id="notice-contact"
          placeholder="e.g. clerk@city.gov or City Hall dropbox"
          value={form.contact_info}
          onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, contact_info: value })); }}
        />
      </div>
      <div className="field" style={{ flex: 1, minWidth: 200 }}>
        <label htmlFor="notice-url">Attachment / PDF (URL or Upload)</label>
        <input
          id="notice-url"
          placeholder="https://... or upload below"
          value={form.attachment_url}
          onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, attachment_url: value })); }}
        />
        <input
          key={fileInputKey}
          type="file"
          aria-label="Upload notice attachment"
          accept=".pdf,.png,.jpg,.jpeg,.doc,.docx"
          style={{ marginTop: 4, fontSize: '.8rem' }}
          onChange={handleFileChosen}
        />
        {pdfWarn && (
          <div className="muted" role="alert" style={{ color: 'var(--cd-amber-800)', fontSize: '.8rem', marginTop: 4 }}>
            {pdfWarn}
          </div>
        )}
      </div>
      {(hasPicture || form.attachment_alt) && (
        <div className="field" style={{ flexBasis: '100%' }}>
          <label htmlFor="notice-alt">Image description{needsDescription ? ' (required)' : ''}</label>
          <input
            id="notice-alt"
            required={needsDescription}
            maxLength={2000}
            placeholder="What the attached picture shows, for people who cannot see it"
            value={form.attachment_alt}
            onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, attachment_alt: value })); }}
          />
        </div>
      )}
      <div className="field" style={{ minWidth: 150 }}>
        <label htmlFor="notice-deadline">Deadline Date (Bids/Jobs)</label>
        <input
          id="notice-deadline"
          type="date"
          value={form.deadline_at}
          onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, deadline_at: value })); }}
        />
      </div>
      <div className="field" style={{ minWidth: 150 }}>
        <label htmlFor="notice-expires">Auto-Hide After Date</label>
        <input
          id="notice-expires"
          type="date"
          value={form.expires_at}
          onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, expires_at: value })); }}
        />
      </div>
    </div>
  );
}
