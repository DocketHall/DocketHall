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
import { useWatch } from 'react-hook-form';
import { api } from '../../../../core/api.js';
import BusyButton from '../../../../core/BusyButton.jsx';
import CloseDialogButton from '../../../../core/CloseDialogButton.jsx';
import Field from '../../../../core/Field.jsx';
import Form from '../../../../core/Form.jsx';
import { useAppForm } from '../../../../core/form.js';
import { changedFields } from '../../../../core/formFields.js';
import { refresh } from '../../../../core/loaded.js';
import ModalDialog from '../../../../core/ModalDialog.jsx';
import ModalHeader from '../../../../core/ModalHeader.jsx';
import type { BlogPostOut } from '../../../../core/apiTypes/index.js';
import RichTextField from '../../RichTextField.jsx';
import type { BlogCategory, ReadPost } from '../types.js';

const isScheduled = (post: ReadPost | null) => post?.computed_status === 'scheduled';
const isLive = (post: ReadPost | null) => Boolean(post?.is_published) && !isScheduled(post);

const formOf = (post: ReadPost) => ({
  category_id: String(post.category_id),
  title: post.title || '',
  author_name: post.author_name || '',
  lead_in: post.lead_in || '',
  body: post.body || '',
  tags_text: Array.isArray(post.tags) ? post.tags.join(', ') : '',
  is_featured: Boolean(post.is_featured),
  // A scheduled post is not live yet, so the box starts clear; leaving it clear keeps the schedule.
  is_published: isLive(post),
  include_in_rss: Boolean(post.include_in_rss),
  notify_subscribers: isLive(post) || isScheduled(post) ? Boolean(post.notify_on_publish) : true,
});
type PostFields = ReturnType<typeof formOf>;

const payloadOf = ({ tags_text, ...form }: PostFields) => ({
  ...form,
  category_id: Number(form.category_id),
  title: form.title.trim(),
  author_name: form.author_name.trim(),
  lead_in: form.lead_in.trim(),
  body: form.body.trim(),
  tags: tags_text,
});

interface PostModalProps {
  /** Null for a new post. */
  post: ReadPost | null;
  categories: BlogCategory[];
  /** What a new post starts with. */
  startsWith: Pick<PostFields, 'category_id' | 'author_name'>;
  onClose: () => void;
  onSaved: (saved: BlogPostOut) => void;
}

export default function PostModal({ post, categories, startsWith, onClose, onSaved }: PostModalProps) {
  const form = useAppForm({
    values: post ? formOf(post) : {
      title: '', lead_in: '', body: '', tags_text: '', is_featured: false, is_published: true, include_in_rss: true, notify_subscribers: true, ...startsWith,
    },
    record: post?.id ?? null,
    send: (values) => {
      const payload = payloadOf(values);
      if (!post) {
        return api<BlogPostOut>('/api/blog/posts', { method: 'POST', body: JSON.stringify({ ...payload, notify_subscribers: values.is_published && values.notify_subscribers }) });
      }
      const changes = changedFields(payload, payloadOf(formOf(post)));
      // No start date means "now"; an older date in the future would keep the post hidden.
      const body = changes.is_published ? { ...changes, publish_at: null } : changes;
      return api<BlogPostOut>(`/api/blog/posts/${post.id}`, { method: 'PATCH', body: JSON.stringify(body), opened: post });
    },
    done: async (saved) => {
      onClose();
      onSaved(saved);
      await refresh('/api/blog');
    },
  });
  const [published, notify] = useWatch({ control: form.control, name: ['is_published', 'notify_subscribers'] });
  const live = isLive(post);
  const goLiveLabel = live ? 'Published' : (isScheduled(post) ? 'Publish Now Instead of on Schedule' : 'Publish Immediately');
  return (
    <ModalDialog
      ariaLabelledBy="blog-post-modal-title"
      onClose={onClose}
      busy={form.busy}
      className="modal-backdrop"
    >
      <div className="modal-card lg">
        <ModalHeader id="blog-post-modal-title">{post ? 'Live Edit: Blog Post' : 'Live Edit: New Blog Post'}</ModalHeader>
        <Form of={form} fields={{ body: 'live-post-body', tags: 'live-post-tags' }}>
          <div className="row gap-below">
            <Field label="Post Title" className="field-main" required>
              <input
                id="live-post-title" {...form.register('title')}
              />
            </Field>
            <Field label="Category" className="field-sm" required>
              <select id="live-post-cat"
                {...form.register('category_id')}
              >
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </Field>
          </div>
          <div className="row gap-below">
            <div className="field field-md">
              <label htmlFor="live-post-author">Author / Byline</label>
              <input
                id="live-post-author"
                {...form.register('author_name')}
              />
            </div>
            <div className="field field-md">
              <label htmlFor="live-post-tags">Tags (comma-separated)</label>
              <input
                id="live-post-tags"
                {...form.register('tags_text')}
              />
            </div>
          </div>
          <div className="field gap-below">
            <label htmlFor="live-post-lead">Lead-In Summary</label>
            <textarea
              id="live-post-lead"
              rows={2}
              {...form.register('lead_in')}
            />
          </div>
          <div className="gap-below">
            <RichTextField
              form={form}
              name="body"
              id="live-post-body"
              label="Full Post Content"
              rows={8}
            />
          </div>
          <div className="cluster gap-below">
            <label className="check-option">
              <input
                type="checkbox"
                className="keep-size"
                {...form.register('is_published')}
              />
              <span>{goLiveLabel}</span>
            </label>
            <label className="check-option">
              <input
                type="checkbox"
                className="keep-size"
                {...form.register('is_featured')}
              />
              <span>Featured</span>
            </label>
            <label className="check-option">
              <input
                type="checkbox"
                className="keep-size"
                {...form.register('include_in_rss')}
              />
              <span>Include in RSS</span>
            </label>
            {!live && <label className="check-option">
              <input
                type="checkbox"
                className="keep-size"
                disabled={!published}
                checked={notify && published}
                onChange={(e) => form.set('notify_subscribers', e.target.checked)}
              />
              <span>Notify Subscribers</span>
            </label>}
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={form.busy}>
              {form.busy ? 'Saving…' : 'Save Post'}
            </BusyButton>
            <CloseDialogButton />
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
