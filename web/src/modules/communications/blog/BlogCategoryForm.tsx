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

import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import FileInput from '../../../core/FileInput.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { changedFields } from '../../../core/formFields.js';
import { validationError } from '../../../core/http.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import type { PublicBlogCategoryOut } from '../../../core/apiTypes/index.js';
import RichTextField from '../RichTextField.jsx';
import { COMMENT_POLICY_OPTIONS, EMPTY_CATEGORY, RSS_POLICY_OPTIONS, categoryPayload, categoryToForm } from './blogFields.js';
import type { BlogCategory } from './types.js';

interface BlogCategoryFormProps {
  /** Null for a new category. */
  category: BlogCategory | null;
  /** Another number when another category is opened. */
  visit: number;
  /** Go on editing this category, which was just saved. */
  onKeep: (saved: BlogCategory) => void;
  onClose: () => void;
}

export default function BlogCategoryForm({ category, visit, onKeep, onClose }: BlogCategoryFormProps) {
  const showToast = useToast();
  const form = useAppForm({
    values: { ...(category ? categoryToForm(category) : EMPTY_CATEGORY), image: null as File | null },
    record: visit,
    send: async ({ image, ...values }) => {
      if (!values.name.trim()) throw validationError([{ loc: ['body', 'name'], msg: 'Type a name for the category.' }]);
      const payload = categoryPayload(values);
      const answer = category
        ? await api<PublicBlogCategoryOut>(`/api/blog/categories/${category.id}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, categoryPayload(categoryToForm(category)))), opened: category })
        : await api<PublicBlogCategoryOut>('/api/blog/categories', { method: 'POST', body: JSON.stringify(payload) });
      showToast(category ? 'Blog category updated' : 'Blog category created', 'ok');
      if (!image) return;
      // The category itself exists now: keep editing it, so that saving again does not add a second one.
      onKeep(answer);
      const picture = new FormData();
      picture.append('file', image);
      try {
        await api(`/api/blog/categories/${answer.id}/image`, { method: 'POST', body: picture });
      } catch (err) {
        void refresh('/api/blog');
        throw new Error(`The category was saved, but its image was not uploaded: ${(err as Error /* api() throws nothing else */).message}. Save again to retry.`);
      }
    },
    done: async () => {
      onClose();
      await refresh('/api/blog');
    },
  });
  return (
    <Form of={form} fields={{ header_text: 'blog-cat-header' }}>
      <div className="row gap-below">
        <Field label="Blog Category Name" className="field-main" required>
          <input
            id="blog-cat-name" placeholder="e.g. Mayor's Corner, Public Works Updates"
            {...form.register('name')}
          />
        </Field>
        <div className="field field-md">
          <label htmlFor="blog-cat-comments">Comments Option</label>
          <select
            id="blog-cat-comments"
            {...form.register('comment_policy')}
          >
            {COMMENT_POLICY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </div>
        <div className="field field-md">
          <label htmlFor="blog-cat-rss">RSS Feed Behavior</label>
          <select
            id="blog-cat-rss"
            {...form.register('rss_policy')}
          >
            {RSS_POLICY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </div>
        <div className="field input-xs">
          <label htmlFor="blog-cat-order">Order</label>
          <input
            id="blog-cat-order"
            type="number"
            {...form.register('sort_order')}
          />
        </div>
      </div>

      <div className="field gap-below">
        <label htmlFor="blog-cat-desc">Short Description</label>
        <input
          id="blog-cat-desc"
          placeholder="Brief summary of what this blog category covers..."
          {...form.register('description')}
        />
      </div>

      <div className="gap-below">
        <RichTextField
          form={form}
          name="header_text"
          id="blog-cat-header"
          label="Custom Page / Category Header Text"
          rows={6}
          placeholder="Add custom formatted text shown at the top of this blog category page..."
          helpText="Appears above posts whenever residents filter or browse this category."
        />
      </div>

      <div className="field gap-below">
        <label htmlFor="blog-cat-img">Category Banner Image</label>
        <FileInput
          key={visit}
          id="blog-cat-img"
          kind="web_picture"
          className="keep-size"
          onChange={(e) => form.set('image', e.target.files?.[0] || null)}
        />
        {category?.has_image && (
          <div className="cluster-center gap-above-sm">
            <img
              src={`${category.image_url}?v=${category.updated_at || ''}`}
              alt={category.name}
              className="com-thumb"
            />
            <button
              type="button"
              className="btn sm danger"
              onClick={async () => {
                const updated = await api<PublicBlogCategoryOut>(`/api/blog/categories/${category.id}/image`, { method: 'DELETE' });
                onKeep(updated);
                await refresh('/api/blog');
                showToast('Category image removed', 'ok');
              }}
            >
              Remove Image
            </button>
          </div>
        )}
      </div>

      <div className="cluster-section">
        <label className="check-option">
          <input
            type="checkbox"
            className="keep-size"
            {...form.register('is_public')}
          />
          <span>Visible on Public Portal</span>
        </label>
        <label className="check-option">
          <input
            type="checkbox"
            className="keep-size"
            {...form.register('allow_subscriptions')}
          />
          <span>Allow Email Subscriptions</span>
        </label>
        <label className="check-option">
          <input
            type="checkbox"
            className="keep-size"
            {...form.register('show_on_home')}
          />
          <span>Show Posts on Portal Homepage Feed</span>
        </label>
      </div>

      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>
          {form.busy ? 'Saving…' : (category ? 'Save Category' : 'Add Category')}
        </BusyButton>
        {category && (
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
        )}
      </div>
    </Form>
  );
}
