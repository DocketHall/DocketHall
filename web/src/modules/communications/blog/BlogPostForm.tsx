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

import type { Ref } from 'react';
import { useWatch } from 'react-hook-form';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { changedFields } from '../../../core/formFields.js';
import { validationError } from '../../../core/http.js';
import { refresh } from '../../../core/loaded.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import { useToast } from '../../../core/toast.jsx';
import type { BlogPostOut } from '../../../core/apiTypes/index.js';
import BlogPostFields from './BlogPostFields.jsx';
import BlogPostImageField from './BlogPostImageField.jsx';
import BlogPostOptions from './BlogPostOptions.jsx';
import { COMMENT_POLICY_OPTIONS, EMPTY_POST, POLICY_LABELS, postPayload, postToForm } from './blogFields.js';
import type { BlogCategory, BlogPost } from './types.js';

interface BlogPostFormProps {
  /** Null for a new post. */
  post: BlogPost | null;
  /** Another number when another post is opened. */
  visit: number;
  headingRef: Ref<HTMLHeadingElement>;
  categories: BlogCategory[];
  /** Go on editing this post, which was just saved. */
  onKeep: (saved: BlogPost) => void;
  onClose: () => void;
}

export default function BlogPostForm({ post, visit, headingRef, categories, onKeep, onClose }: BlogPostFormProps) {
  const showToast = useToast();
  // A post goes in the first category until another is chosen.
  const saved = post ? postToForm(post) : { ...EMPTY_POST, category_id: String(categories[0]?.id ?? '') };
  const form = useAppForm({
    values: { ...saved, image: null as File | null },
    record: visit,
    send: async (values) => {
      if (!Number(values.category_id)) throw validationError([{ loc: ['body', 'category_id'], msg: 'Create or select a blog category first' }]);
      const payload = postPayload(values);
      const answer = post
        ? await api<BlogPostOut>(`/api/blog/posts/${post.id}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, postPayload(postToForm(post)))), opened: post })
        : await api<BlogPostOut>('/api/blog/posts', { method: 'POST', body: JSON.stringify(payload) });
      showToast(post ? 'Blog post updated' : 'Blog post saved', 'ok');
      if (!values.image) return;
      // The post itself exists now: keep editing it, so that saving again does not add a second one.
      onKeep(answer);
      const picture = new FormData();
      picture.append('file', values.image);
      picture.append('image_alt', payload.image_alt);
      picture.append('image_decorative', String(payload.image_decorative));
      try {
        await api(`/api/blog/posts/${answer.id}/image`, { method: 'POST', body: picture });
      } catch (err) {
        void refresh('/api/blog');
        throw new Error(`The post was saved, but its image was not uploaded: ${(err as Error /* api() throws nothing else */).message}. Save again to retry.`);
      }
    },
    done: async () => {
      onClose();
      await refresh('/api/blog');
    },
  });
  const [title, categoryId, published] = useWatch({ control: form.control, name: ['title', 'category_id', 'is_published'] });
  const category = categories.find((c) => String(c.id) === categoryId) || null;
  usePageTitle(post && `Editing: ${title}`);

  return (
    <div className="card">
      <h2 ref={headingRef} tabIndex={-1}>{post ? 'Edit Blog Post' : 'Create Blog Post'}</h2>
      {categories.length === 0 ? (
        <p className="muted flush">
          Create a blog category first under the <strong>Categories &amp; Custom Headers</strong> tab before adding posts.
        </p>
      ) : (
        <Form of={form} fields={{ body: 'blog-post-body', tags: 'blog-post-tags' }}>
          <BlogPostFields form={form} categories={categories} />

          <div className="row gap-below align-top">
            <BlogPostImageField form={form} post={post} visit={visit} onKeep={onKeep} />

            <div className="field field-md">
              <label htmlFor="blog-post-comments">Comment Setting Override</label>
              <select
                id="blog-post-comments"
                {...form.register('comment_policy_override')}
              >
                <option value="inherit">
                  Inherit Category ({POLICY_LABELS[category?.comment_policy || 'moderated']})
                </option>
                {COMMENT_POLICY_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </div>
          </div>

          <BlogPostOptions
            form={form}
            category={category}
            decided={Boolean(post?.is_published) && post?.computed_status !== 'scheduled'}
          />

          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={form.busy}>
              {form.busy ? 'Saving…' : (post ? 'Save Changes' : (published ? 'Save & Publish Post' : 'Save Draft'))}
            </BusyButton>
            {post && (
              <button type="button" className="btn" onClick={onClose}>
                Cancel
              </button>
            )}
          </div>
        </Form>
      )}
    </div>
  );
}
