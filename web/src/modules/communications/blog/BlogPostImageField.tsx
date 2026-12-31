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
import type { ShowToast } from '../../../core/toast.jsx';
import type { usePostFormState } from './useBlogFormState.js';
import FileInput from '../../../core/FileInput.jsx';
import type { BlogPostOut } from '../../../core/apiTypes/index.js';

/** The cover image of a post and its description for screen readers. */
type PostState = ReturnType<typeof usePostFormState>;

type BlogPostImageFieldProps = Pick<PostState,
  'postForm' | 'setPostForm' | 'postImageFile' | 'setPostImageFile' | 'postImageInputKey' | 'editingPostObj' | 'setEditingPostObj'> & {
  showToast: ShowToast;
};

export default function BlogPostImageField({
  postForm, setPostForm, postImageFile, setPostImageFile, postImageInputKey,
  editingPostObj, setEditingPostObj, showToast,
}: BlogPostImageFieldProps) {
  return (
    <div className="field field-lg">
      <label htmlFor="blog-post-img">Featured Cover Image</label>
      <FileInput
        key={postImageInputKey}
        id="blog-post-img"
        kind="web_picture"
        onChange={(e) => setPostImageFile(e.target.files?.[0] || null)}
      />
      {editingPostObj?.has_image && (
        <div className="cluster-center gap-above-sm">
          <img
            src={`${editingPostObj.image_url}?v=${editingPostObj.updated_at || ''}`}
            alt={editingPostObj.image_alt || ''}
            className="com-thumb"
          />
          <button
            type="button"
            className="btn sm danger"
            onClick={async () => {
              const updated = await api<BlogPostOut>(`/api/blog/posts/${editingPostObj.id}/image`, { method: 'DELETE' });
              setEditingPostObj(updated);
              setPostForm((f) => ({ ...f, image_mode: '', image_alt: '' }));
              await refresh('/api/blog');
              showToast('Cover image removed', 'ok');
            }}
          >
            Remove Image
          </button>
        </div>
      )}
      {(postImageFile || editingPostObj?.has_image) && (
        <fieldset className="form-section list-grid gap-above-sm">
          <legend className="small-strong">Cover image for screen reader users<RequiredMark /></legend>
          <label className="checkbox-row">
            <input type="radio" name="blog-img-mode" required className="keep-size" checked={postForm.image_mode === 'describe'} onChange={() => setPostForm((f) => ({ ...f, image_mode: 'describe' }))} />
            <span>Describe this image</span>
          </label>
          <label className="checkbox-row">
            <input type="radio" name="blog-img-mode" required className="keep-size" checked={postForm.image_mode === 'decorative'} onChange={() => setPostForm((f) => ({ ...f, image_mode: 'decorative' }))} />
            <span>Decorative (adds no information)</span>
          </label>
          {postForm.image_mode === 'describe' && (
            <Field label="Image description" className="gap-above-sm" required>
              <input
                id="blog-post-img-alt"
                data-field="image_alt" maxLength={500}
                placeholder="What the picture shows, including any text in it"
                value={postForm.image_alt}
                onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, image_alt: value })); }}
              />
            </Field>
          )}
        </fieldset>
      )}
    </div>
  );
}
