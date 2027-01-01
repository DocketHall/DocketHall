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
import { refresh } from '../../../core/loaded.js';
import Field from '../../../core/Field.jsx';
import RequiredMark from '../../../core/RequiredMark.jsx';
import { useToast } from '../../../core/toast.jsx';
import { useWatch } from 'react-hook-form';
import type { AppForm } from '../../../core/form.js';
import type { BlogPost, PostFormValues } from './types.js';
import FileInput from '../../../core/FileInput.jsx';
import type { BlogPostOut } from '../../../core/apiTypes/index.js';

interface BlogPostImageFieldProps {
  form: AppForm<PostFormValues>;
  post: BlogPost | null;
  /** Another number when another post is opened, which empties the box. */
  visit: number;
  onKeep: (post: BlogPost) => void;
}

/** The cover image of a post and its description for screen readers. */
export default function BlogPostImageField({ form, post, visit, onKeep }: BlogPostImageFieldProps) {
  const showToast = useToast();
  const [image, mode] = useWatch({ control: form.control, name: ['image', 'image_mode'] });
  return (
    <div className="field field-lg">
      <label htmlFor="blog-post-img">Featured Cover Image</label>
      <FileInput
        key={visit}
        id="blog-post-img"
        kind="web_picture"
        onChange={(e) => form.set('image', e.target.files?.[0] || null)}
      />
      {post?.has_image && (
        <div className="cluster-center gap-above-sm">
          <img
            src={`${post.image_url}?v=${post.updated_at || ''}`}
            alt={post.image_alt || ''}
            className="com-thumb"
          />
          <button
            type="button"
            className="btn sm danger"
            onClick={async () => {
              const updated = await api<BlogPostOut>(`/api/blog/posts/${post.id}/image`, { method: 'DELETE' });
              form.set('image_mode', '');
              form.set('image_alt', '');
              onKeep(updated);
              await refresh('/api/blog');
              showToast('Cover image removed', 'ok');
            }}
          >
            Remove Image
          </button>
        </div>
      )}
      {(image || post?.has_image) && (
        <fieldset className="form-section list-grid gap-above-sm">
          <legend className="small-strong">Cover image for screen reader users<RequiredMark /></legend>
          <label className="checkbox-row">
            <input type="radio" value="describe" required className="keep-size" {...form.register('image_mode')} />
            <span>Describe this image</span>
          </label>
          <label className="checkbox-row">
            <input type="radio" value="decorative" required className="keep-size" {...form.register('image_mode')} />
            <span>Decorative (adds no information)</span>
          </label>
          {mode === 'describe' && (
            <Field label="Image description" className="gap-above-sm" required>
              <input
                id="blog-post-img-alt"
                maxLength={500}
                placeholder="What the picture shows, including any text in it"
                {...form.register('image_alt')}
              />
            </Field>
          )}
        </fieldset>
      )}
    </div>
  );
}
