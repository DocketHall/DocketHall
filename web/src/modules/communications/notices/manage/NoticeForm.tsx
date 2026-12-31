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
import Field from '../../../../core/Field.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import Form from '../../../../core/Form.jsx';
import { useState } from 'react';
import type { Ref } from 'react';
import { useWatch } from 'react-hook-form';
import { api, NotConfirmed } from '../../../../core/api.js';
import { useAppForm } from '../../../../core/form.js';
import { holdFocus } from '../../../../core/holdFocus.js';
import { refresh } from '../../../../core/loaded.js';
import { editedFields } from '../../../../core/recordForm.js';
import { useToast } from '../../../../core/toast.jsx';
import { uploadFile } from '../../../../core/uploadFile.js';
import type { StaffNoticeOut } from '../../../../core/apiTypes/index.js';
import { EMPTY_FORM, markDescriptionError, noticeToForm } from './constants.js';
import { useNoticeCategories } from './useNoticeCategories.js';
import NoticeAttachmentFields from './NoticeAttachmentFields.jsx';
import type { Notice, NoticeDraft, NoticeFormValues } from '../../types.js';

interface NoticeFormProps {
  /** Null for a new post. */
  notice: Notice | null;
  headingRef: Ref<HTMLHeadingElement>;
  /** Go on editing this post, which was just saved. */
  onKeep: (saved: Notice) => void;
  onClose: (options?: { saved?: boolean }) => void;
}

const trimmed = (draft: NoticeDraft) => (
  Object.fromEntries(Object.entries(draft).map(([name, value]) => [name, typeof value === 'string' ? value.trim() : value])) as unknown as NoticeDraft
);

/** Give it another `key` for another post. */
export default function NoticeForm({ notice, headingRef, onKeep, onClose }: NoticeFormProps) {
  const showToast = useToast();
  const categories = useNoticeCategories();
  // Not what is saved meanwhile: a new post with a file is a draft at first, and its box still says to publish it.
  const [values] = useState<NoticeFormValues>(() => ({ ...(notice ? noticeToForm(notice) : EMPTY_FORM), file: null }));

  const [filesStored, setFilesStored] = useState(0);

  /** Save the text, then the file, then what remains: publishing waits until the file is accepted. */
  async function save({ file, ...typed }: NoticeFormValues) {
    const payload = trimmed(typed);
    let saved = notice;
    try {
      if (!saved) {
        const created = await api<StaffNoticeOut>('/api/notices', { method: 'POST', body: JSON.stringify(file ? { ...payload, is_published: false } : payload) });
        if (!file) return;
        saved = created;
        onKeep(saved);
      }
      if (file) {
        const uploaded = await uploadFile<StaffNoticeOut>(`/api/notices/${saved.id}/attachment`, file, { alt_text: payload.attachment_alt });
        payload.attachment_url = uploaded.attachment_url;
        saved = { ...saved, attachment_url: uploaded.attachment_url, attachment_alt: payload.attachment_alt, attachment_filename: uploaded.attachment_filename || file.name };
        onKeep(saved);
        fileStored(uploaded.attachment_url);
      }
      const opened = noticeToForm(saved);
      const changes = editedFields(opened, payload);
      if (Object.keys(changes).length) await api<StaffNoticeOut>(`/api/notices/${saved.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened });
    } catch (err) {
      void refresh('/api/notices');
      const shown = markDescriptionError(err);
      if (notice || !saved) throw shown;
      throw Object.assign(new Error(`Saved as a draft, not published.${err instanceof NotConfirmed ? '' : ` ${shown.message}`}`), { detail: shown.detail });
    }
  }

  const form = useAppForm({
    values,
    send: async (typed) => {
      // The form is left on success, taking the pressed button with it.
      const restore = notice ? null : holdFocus();
      await save(typed);
      return restore;
    },
    done: async (restore) => {
      showToast(notice ? 'Post updated' : 'Post created', 'ok');
      onClose({ saved: true });
      restore?.();
      await refresh('/api/notices');
    },
  });

  /** It is not sent a second time when only the rest is refused. */
  function fileStored(url: string) {
    form.set('attachment_url', url);
    form.set('file', null);
    setFilesStored((n) => n + 1);
  }

  const body = useWatch({ control: form.control, name: 'body' });
  return (
    <div className="card">
      <h2 ref={headingRef} tabIndex={-1}>{notice ? 'Edit Post' : 'Create News, Notice, Bid, or Job Posting'}</h2>
      <Form of={form} fields={{ alt_text: 'notice-alt' }}>
        <div className="row gap-below">
          <Field label="Title" className="field-main" required>
            <input
              id="notice-title" placeholder="e.g. Public Hearing: Zoning Ordinance Amendment / Street Sweeping RFP"
              {...form.register('title')}
            />
          </Field>
          <div className="field field-sm">
            <label htmlFor="notice-cat">Category</label>
            <select
              id="notice-cat"
              {...form.register('category')}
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
              {...form.register('department')}
            />
          </div>
        </div>

        <div className="field gap-below">
          <label htmlFor="notice-summary">Short Summary (shown on list cards)</label>
          <input
            id="notice-summary"
            placeholder="1–2 sentence overview for residents or vendors..."
            {...form.register('summary')}
          />
        </div>

        <div className="field gap-below">
          <label htmlFor="notice-body">Full Details</label>
          <textarea
            id="notice-body"
            rows={4}
            placeholder="Full announcement, hearing time/location, bid specifications, or job qualifications..."
            {...form.register('body')}
          />
          {getLinkTextWarnings(body).map((w) => (
            <div key={w} className="muted text-warn subtitle" role="status">{w}</div>
          ))}
        </div>

        {/* The box is empty again once its file is stored. */}
        <NoticeAttachmentFields key={filesStored} form={form} notice={notice} />

        <div className="cluster-section">
          <label className="check-option">
            <input
              type="checkbox"
              className="keep-size"
              {...form.register('is_published')}
            />
            <span>Published on Public Portal</span>
          </label>
          <label className="check-option">
            <input
              type="checkbox"
              className="keep-size"
              {...form.register('is_pinned')}
            />
            <span>Pin to top</span>
          </label>
          {!notice?.is_published && (
            <label className="check-option">
              <input
                type="checkbox"
                className="keep-size"
                {...form.register('notify_subscribers')}
              />
              <span>Email News, Notices &amp; Bids Subscribers When Published</span>
            </label>
          )}
        </div>

        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={form.busy}>
            {form.busy ? 'Saving…' : (notice ? 'Save Changes' : 'Publish Post')}
          </BusyButton>
          <button
            type="button"
            className="btn"
            onClick={() => onClose()}
          >
            Cancel
          </button>
        </div>
      </Form>
    </div>
  );
}
