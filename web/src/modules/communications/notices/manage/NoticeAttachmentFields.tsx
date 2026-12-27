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
import RequiredMark from '../../../../core/RequiredMark.jsx';
import type { NoticesVm } from './useNoticeEditing.js';
import FileInput from '../../../../core/FileInput.jsx';

export default function NoticeAttachmentFields({ vm }: { vm: NoticesVm }) {
  const { form, setForm, fileInputKey, handleFileChosen, pdfWarn, attachFile, storedFile, baseForm, editingId } = vm;
  const hasPicture = attachFile
    ? IMAGE_FILE_RE.test(attachFile.name)
    : IMAGE_FILE_RE.test(storedFile) && form.attachment_url === baseForm.attachment_url;
  // The server refuses to publish, or to add a picture to a live post, without a description.
  const needsDescription = hasPicture && form.is_published && (Boolean(attachFile) || !editingId || !baseForm.is_published);
  return (
    <div className="row gap-below">
      <div className="field field-md">
        <label htmlFor="notice-contact">Contact / How to Apply or Submit</label>
        <input
          id="notice-contact"
          placeholder="e.g. clerk@city.gov or City Hall dropbox"
          value={form.contact_info}
          onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, contact_info: value })); }}
        />
      </div>
      <div className="field field-md">
        <label htmlFor="notice-url">Attachment / PDF (URL or Upload)</label>
        <input
          id="notice-url"
          placeholder="https://... or upload below"
          value={form.attachment_url}
          onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, attachment_url: value })); }}
        />
        <label htmlFor="notice-file">Upload notice attachment</label>
        <FileInput
          key={fileInputKey}
          id="notice-file"
          kind="notice_file"
          className="help-text"
          onChange={handleFileChosen}
        />
        {pdfWarn && (
          <div className="muted text-warn subtitle" role="alert">
            {pdfWarn}
          </div>
        )}
      </div>
      {(hasPicture || form.attachment_alt) && (
        <div className="field full-basis">
          <label htmlFor="notice-alt">Image description{needsDescription && <RequiredMark />}</label>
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
      <div className="field field-sm">
        <label htmlFor="notice-deadline">Deadline Date (Bids/Jobs)</label>
        <input
          id="notice-deadline"
          type="date"
          value={form.deadline_at}
          onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, deadline_at: value })); }}
        />
      </div>
      <div className="field field-sm">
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
